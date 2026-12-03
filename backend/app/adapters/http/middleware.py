"""Audit-context middleware.

This is the "authentication filter" from `SKILL.md` 1.11. It performs exactly
seven steps in this order (`SKILL.md` 5.2):

1. Extract the bearer token from the `Authorization` header.
2. Verify the signature. The public key comes from the project's **JWKS**;
   the symmetric secret (`SUPABASE_JWT_SECRET`) is used only when the project
   has symmetric keys (ADR-31, checklist Gate 2).
3. Verify `exp`, `aud`, and `iss`. The expected issuer is
   `{SUPABASE_URL}/auth/v1`, not an application-invented string.
4. Verify that `session_id` has not been revoked.
5. Resolve the profile (role and organization) from `perfiles`.
6. Build `AuditContext` and resolve the actor's **effective permissions** once
   per request.
7. On failure, use an **anonymous context**. Protected endpoints call a guard,
   and the guard raises 401.

Two non-negotiable rules:

- Read the token **only** from the `Authorization` header, never from the body
  or query string (CE-05).
- An invalid credential does **not** immediately return 401; it creates an
  anonymous context. The protected-route guard raises 401, so public routes
  (such as `/health`) still respond without a token.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import jwt
from fastapi import Request
from jwt.jwks_client import PyJWKClient
from starlette.datastructures import Headers
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.adapters.supabase.audit import SupabaseAuditRepository
from app.adapters.supabase.client import DataClient
from app.adapters.supabase.permissions import PermissionsRepositorySupabase
from app.adapters.supabase.profiles import PerfilRepositorySupabase
from app.adapters.supabase.sessions import RevokedSessionRepositorySupabase
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.get_profile import GetProfile
from app.application.use_cases.permissions import ResolvePermissions
from app.config import Config
from app.domain.entities.audit import AuditEvent
from app.domain.entities.credential import SessionCredential
from app.domain.errors import ProfileNotFoundError, UnexpectedError

logger = logging.getLogger(__name__)

# The audience Supabase Auth issues for a user with an active session.
# `Config` does not expose it as an environment variable yet; use the Supabase
# Auth convention in the meantime (HU-01, section 4).
AUTHENTICATED_AUDIENCE = "authenticated"

# Required claims for a session token. The token is invalid if any are missing:
# a token without `session_id` cannot be revoked.
REQUIRED_CLAIMS = ("exp", "aud", "iss", "sub", "session_id")

BEARER_PREFIX = "bearer"

# Symmetric algorithm; only applies to projects with symmetric keys.
SYMMETRIC_ALGORITHM = "HS256"

# Asymmetric algorithms; verified with the project's JWKS.
ASYMMETRIC_ALGORITHMS = (
    "RS256",
    "RS384",
    "RS512",
    "PS256",
    "PS384",
    "PS512",
    "ES256",
    "ES384",
    "ES512",
    "EdDSA",
)

# Audit action for a repeated Authorization header (CE-07).
AUTHORIZATION_HEADER_ANOMALY_ACTION = "session.authorization_header_anomaly"


class InvalidTokenError(Exception):
    """The token failed validation.

    The reason is logged and **not** returned to the client: distinguishing an
    invalid signature from an expired token would help someone guess tokens.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class ExtractedToken:
    """Token from the `Authorization` header and whether the header was repeated."""

    token: str | None
    repeated_header: bool


def extract_token(headers: Headers) -> ExtractedToken:
    """Read the token **only** from the `Authorization` header.

    - `Authorization: Bearer <token>` -> return the token.
    - `Authorization: Bearer` (no token) -> return nothing (CE-01).
    - `Authorization: <token>` (no `Bearer`) -> return nothing (CE-02); the
      backend does not guess the format.
    - Leading or trailing whitespace -> trim it (CE-03).
    - Repeated header -> use the first value and mark the anomaly (CE-07).

    A repeated header may arrive as two header fields or as one comma-separated
    value. Both forms are handled the same way.
    """
    values = headers.getlist("authorization")
    if not values:
        return ExtractedToken(token=None, repeated_header=False)

    repeated = len(values) > 1
    value = values[0].strip()

    if "," in value:
        # Multiple credentials in one header: use the first one.
        repeated = True
        value = value.split(",", 1)[0].strip()

    if not value:
        return ExtractedToken(token=None, repeated_header=repeated)

    parts = value.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != BEARER_PREFIX:
        return ExtractedToken(token=None, repeated_header=repeated)

    token = parts[1].strip()
    if not token:
        return ExtractedToken(token=None, repeated_header=repeated)
    return ExtractedToken(token=token, repeated_header=repeated)


class TokenValidator:
    """Verify tokens issued by Supabase Auth.

    The default path uses the project's **public keys** (JWKS), as used by
    projects with asymmetric keys. The JWKS header identifies the algorithm.

    `SUPABASE_JWT_SECRET` is the alternative path and applies only to `HS256`
    tokens from projects with symmetric keys. The variable's presence in the
    environment does **not** choose the algorithm; the token does. A project
    with asymmetric keys continues to validate through JWKS even if the old
    secret remains in the environment, as required by Gate 2.

    Verified against the local stack on 2026-11-28: the access token is signed
    with `ES256`, and the project's JWKS publishes the corresponding `ES256`
    key even when the symmetric secret remains in the environment.
    """

    def __init__(self, config: Config, cliente_jwks: PyJWKClient | None = None) -> None:
        self._config = config
        self._secret = config.supabase_jwt_secret
        self._jwks_client = cliente_jwks or PyJWKClient(config.jwks_url)

    async def validate(self, token: str) -> SessionCredential:
        """Return the credential established by the token or raise an error.

        Raise `InvalidTokenError` for **any** token that fails validation:
        malformed, tampered signature, expired, wrong project `aud` or `iss`,
        or a missing claim.
        """
        claims = await self._decode(token)
        return _credential_from_claims(claims)

    async def _decode(self, token: str) -> dict[str, Any]:
        options = {
            "require": list(REQUIRED_CLAIMS),
            "verify_aud": True,
            "verify_iss": True,
            "verify_exp": True,
        }
        algorithm = _token_algorithm(token)

        try:
            if algorithm == SYMMETRIC_ALGORITHM:
                if self._secret is None:
                    raise InvalidTokenError("sin_secreto_para_hs256")
                return jwt.decode(
                    token,
                    self._secret,
                    algorithms=[SYMMETRIC_ALGORITHM],
                    audience=AUTHENTICATED_AUDIENCE,
                    issuer=self._config.jwt_issuer,
                    options=options,
                )
            if algorithm not in ASYMMETRIC_ALGORITHMS:
                raise InvalidTokenError("algoritmo_no_permitido")
            key = await asyncio.to_thread(
                self._jwks_client.get_signing_key_from_jwt,
                token,
            )
            return jwt.decode(
                token,
                key.key,
                algorithms=[key.algorithm_name],
                audience=AUTHENTICATED_AUDIENCE,
                issuer=self._config.jwt_issuer,
                options=options,
            )
        except InvalidTokenError:
            raise
        except jwt.PyJWTError as exc:
            raise InvalidTokenError(type(exc).__name__) from exc
        except Exception as exc:  # pragma: no cover - network failure, not a token error
            raise InvalidTokenError(type(exc).__name__) from exc


def _token_algorithm(token: str) -> str:
    """Return the algorithm the token claims was used to sign it.

    Read it **without verification** because the signature has not been
    validated yet. It only determines where to obtain the verification key.
    """
    try:
        segment = token.split(".")[0]
        padding = "=" * ((4 - len(segment) % 4) % 4)
        header = json.loads(
            base64.urlsafe_b64decode(segment + padding).decode("utf-8"),
        )
    except (ValueError, IndexError, UnicodeDecodeError) as exc:
        raise InvalidTokenError("token_malformado") from exc
    if not isinstance(header, dict):
        raise InvalidTokenError("token_malformado")
    return str(header.get("alg", ""))


def _credential_from_claims(claims: dict[str, Any]) -> SessionCredential:
    """Map verified claims to a domain credential."""
    try:
        user_id = UUID(str(claims["sub"]))
        session_id = str(claims["session_id"])
        expires_at = datetime.fromtimestamp(int(claims["exp"]), tz=UTC)
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidTokenError("claims_invalidos") from exc

    email = claims.get("email")
    return SessionCredential(
        user_id=user_id,
        session_id=session_id,
        expires_at=expires_at,
        email=str(email) if email else None,
    )


class AuditContextMiddleware(BaseHTTPMiddleware):
    """Build the context before the request handler.

    Invalid credentials create an **anonymous** context, not an immediate 401.
    Protected endpoints call a guard.
    """

    def __init__(self, app: Any, config: Config) -> None:
        super().__init__(app)
        self._config = config
        self._validator = TokenValidator(config)

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        http_client = getattr(request.app.state, "cliente_http", None)
        extracted = extract_token(request.headers)

        credential: SessionCredential | None = None
        profile: ProfileDTO | None = None
        data_client: DataClient | None = None

        if extracted.token is not None:
            if http_client is None:
                raise UnexpectedError("The data client has not been initialized")
            data_client = DataClient(http=http_client, token=extracted.token)
            credential = await self._resolve_credential(extracted.token, data_client)
            profile = await self._resolve_profile(credential, data_client)

        request.state.cliente_datos = data_client
        request.state.credencial = credential
        request.state.profile = profile
        request.state.audit = await self._build_context(
            request,
            credential,
            profile,
            data_client,
        )

        if extracted.repeated_header:
            await self._log_anomaly(request, credential, data_client)

        return await call_next(request)

    async def _resolve_credential(
        self,
        token: str | None,
        data_client: DataClient,
    ) -> SessionCredential | None:
        """Steps 2-4: signature, `exp`/`aud`/`iss`, and revocation."""
        if token is None:
            return None

        try:
            credential = await self._validator.validate(token)
        except InvalidTokenError as exc:
            logger.warning("Token rejected: %s", exc.reason)
            return None

        revoked = await RevokedSessionRepositorySupabase(data_client).is_revoked(
            credential.session_id,
        )
        if revoked:
            logger.info("Session revoked: %s", credential.session_id)
            return None

        return credential

    async def _resolve_profile(
        self,
        credential: SessionCredential | None,
        data_client: DataClient,
    ) -> ProfileDTO | None:
        """Step 5: resolve the user's profile (role and organization).

        A user without a profile has no role or organization in the context but
        **remains authenticated**: return `403 perfil_inexistente` (SP-07), not
        401.
        """
        if credential is None:
            return None
        try:
            return await GetProfile(PerfilRepositorySupabase(data_client)).execute(
                credential.user_id,
            )
        except ProfileNotFoundError:
            return None

    async def _log_anomaly(
        self,
        request: Request,
        credential: SessionCredential | None,
        data_client: DataClient | None,
    ) -> None:
        """Record a repeated `Authorization` header (CE-07).

        Use the first value and record the anomaly in the audit log. The event
        can only be written when the actor is identified: the `auditoria`
        policy rejects rows without the actor's `usuario_id`.
        """
        logger.warning("Repeated Authorization header on %s", request.url.path)
        if credential is None or data_client is None:
            return
        try:
            await SupabaseAuditRepository(data_client).record(
                AuditEvent(
                    actor=credential.email or str(credential.user_id),
                    action=AUTHORIZATION_HEADER_ANOMALY_ACTION,
                    entity="session",
                    user_id=credential.user_id,
                    details={"anomaly": "repeated_authorization_header"},
                    ip=request.client.host if request.client else None,
                    user_agent=request.headers.get("user-agent"),
                ),
            )
        except Exception:
            logger.exception("Failed to record the authorization-header anomaly")

    async def _build_context(
        self,
        request: Request,
        credential: SessionCredential | None,
        profile: ProfileDTO | None,
        data_client: DataClient | None,
    ) -> AuditContext:
        """Step 6: build the `AuditContext` received by use cases.

        Resolve **effective permissions** here, once per request. Use cases
        check permissions but do not resolve them. Without a profile, there are
        no permissions; a deactivated user has none (SP-03).
        """
        context = AuditContext(
            user_id=credential.user_id if credential else None,
            name=_actor_name(credential, profile),
            session_id=credential.session_id if credential else None,
            role=profile.role if profile else None,
            organization_id=profile.organization_id if profile else None,
            action=None,
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )

        if credential is None or profile is None or data_client is None:
            return context

        permissions = await ResolvePermissions(PermissionsRepositorySupabase(data_client)).execute(
            context
        )
        return replace(context, permissions=permissions)


def _actor_name(credential: SessionCredential | None, profile: ProfileDTO | None) -> str | None:
    """Return the actor's name for the audit log."""
    if profile is not None:
        if profile.display_name:
            return profile.display_name
        parts = [profile.first_names, profile.last_name]
        if profile.second_last_name:
            parts.append(profile.second_last_name)
        return " ".join(parts)
    if credential is not None:
        return credential.email
    return None
