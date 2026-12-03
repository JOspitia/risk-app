"""Tests for token validation.

These cover the seven steps in `SKILL.md` 5.2. Every failure must reject the
token, **never** produce a 500. Test the validator directly, without a database
or network access.

Test both signature-validation paths:

- **HS256**, using `SUPABASE_JWT_SECRET`, for projects with symmetric keys.
- **JWKS**, using the project's public keys, which is the default path (ADR-31,
  checklist Gate 2). Serve JWKS from a local file so the test needs no network.
"""

from __future__ import annotations

import time
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from jwt.jwks_client import PyJWKClient

from app.adapters.http.middleware import InvalidTokenError, TokenValidator
from app.config import Config

pytestmark = pytest.mark.unit

TEST_KEY_ID = "test-key"


class InMemoryJwksClient(PyJWKClient):
    """The real PyJWT client with JWKS fetching served from memory.

    Replace **only** the fetch operation; PyJWT still selects the key by `kid`
    and verifies the signature. The test opens no socket.
    """

    def __init__(self, jwks: dict[str, Any]) -> None:
        super().__init__(uri="https://example.supabase.co/auth/v1/.well-known/jwks.json")
        self._jwks = jwks

    def fetch_data(self) -> Any:
        return self._jwks


def _claims(**overrides: Any) -> dict[str, Any]:
    now = int(time.time())
    base: dict[str, Any] = {
        "iss": "https://example.supabase.co/auth/v1",
        "sub": "3ad2a179-04be-4023-86ff-9bfb0660adf7",
        "aud": "authenticated",
        "exp": now + 3600,
        "iat": now,
        "session_id": "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd",
        "email": "ana@example.co",
        "role": "authenticated",
    }
    base.update(overrides)
    return base


class TestValidToken:
    """A well-formed token passes and produces a credential."""

    async def test_returns_the_credential(
        self,
        test_config: Config,
        test_token: Any,
    ) -> None:
        credential = await TokenValidator(test_config).validate(test_token())
        assert str(credential.user_id) == "3ad2a179-04be-4023-86ff-9bfb0660adf7"
        assert credential.session_id == "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd"
        assert credential.email == "ana@example.co"
        assert credential.expires_at.timestamp() > time.time()

    def test_expected_issuer_is_the_project_issuer(self, test_config: Config) -> None:
        """`iss` is `{SUPABASE_URL}/auth/v1`, not an application-defined string."""
        assert test_config.jwt_issuer == "https://example.supabase.co/auth/v1"


class TestRejectedTokens:
    """Reject every invalid token without exposing distinct exceptions."""

    async def test_malformed_token(self, test_config: Config) -> None:
        with pytest.raises(InvalidTokenError):
            await TokenValidator(test_config).validate("this-is-not-a-jwt")

    async def test_opaque_token(self, test_config: Config) -> None:
        with pytest.raises(InvalidTokenError):
            await TokenValidator(test_config).validate("a" * 40)

    async def test_tampered_signature(
        self,
        test_config: Config,
        test_token: Any,
    ) -> None:
        token = test_token()
        tampered = token[:-4] + ("aaaa" if not token.endswith("aaaa") else "bbbb")
        with pytest.raises(InvalidTokenError):
            await TokenValidator(test_config).validate(tampered)

    async def test_token_signed_with_another_secret(self, test_config: Config) -> None:
        # PyJWT warns when an HMAC key is shorter than 32 bytes, and `pyproject.toml`
        # promotes warnings to errors: the incorrect key must also be long enough.
        token = jwt.encode(
            _claims(),
            "not-the-project-secret-but-at-least-32-bytes",
            algorithm="HS256",
        )
        with pytest.raises(InvalidTokenError):
            await TokenValidator(test_config).validate(token)

    async def test_expired_token(self, test_config: Config, test_token: Any) -> None:
        token = test_token(exp=int(time.time()) - 60)
        with pytest.raises(InvalidTokenError):
            await TokenValidator(test_config).validate(token)

    async def test_incorrect_audience(
        self,
        test_config: Config,
        test_token: Any,
    ) -> None:
        token = test_token(aud="another-audience")
        with pytest.raises(InvalidTokenError):
            await TokenValidator(test_config).validate(token)

    async def test_incorrect_issuer(self, test_config: Config, test_token: Any) -> None:
        token = test_token(iss="https://another-project.supabase.co/auth/v1")
        with pytest.raises(InvalidTokenError):
            await TokenValidator(test_config).validate(token)

    async def test_issued_in_the_future(
        self,
        test_config: Config,
        test_token: Any,
    ) -> None:
        """CE-08: `exp` is in the past and `iat` is in the future."""
        token = test_token(exp=int(time.time()) - 60, iat=int(time.time()) + 3600)
        with pytest.raises(InvalidTokenError):
            await TokenValidator(test_config).validate(token)

    async def test_missing_session_id(
        self,
        test_config: Config,
        test_secret: str,
    ) -> None:
        """A token without `session_id` cannot be revoked and is unusable."""
        claims = _claims()
        del claims["session_id"]
        token = jwt.encode(claims, test_secret, algorithm="HS256")
        with pytest.raises(InvalidTokenError):
            await TokenValidator(test_config).validate(token)

    async def test_missing_subject(self, test_config: Config, test_secret: str) -> None:
        claims = _claims()
        del claims["sub"]
        token = jwt.encode(claims, test_secret, algorithm="HS256")
        with pytest.raises(InvalidTokenError):
            await TokenValidator(test_config).validate(token)


class TestJwksValidation:
    """The default path: the project's public keys (ADR-31)."""

    @staticmethod
    def _jwks() -> tuple[dict[str, Any], ec.EllipticCurvePrivateKey]:
        private_key = ec.generate_private_key(ec.SECP256R1())
        jwk = jwt.algorithms.ECAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
        jwk.update({"kid": TEST_KEY_ID, "alg": "ES256", "use": "sig"})
        return {"keys": [jwk]}, private_key

    def _jwks_validator(
        self,
        test_config: Config,
        jwks: dict[str, Any],
    ) -> TokenValidator:
        config = test_config.model_copy(update={"supabase_jwt_secret": None})
        return TokenValidator(config, jwks_client=InMemoryJwksClient(jwks))

    async def test_accepts_token_signed_with_jwks_key(
        self,
        test_config: Config,
    ) -> None:
        jwks, private_key = self._jwks()
        token = jwt.encode(
            _claims(),
            private_key,
            algorithm="ES256",
            headers={"kid": TEST_KEY_ID},
        )

        credential = await self._jwks_validator(test_config, jwks).validate(token)
        assert str(credential.user_id) == "3ad2a179-04be-4023-86ff-9bfb0660adf7"
        assert credential.session_id == "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd"

    async def test_rejects_token_signed_with_another_key(
        self,
        test_config: Config,
    ) -> None:
        jwks, _ = self._jwks()
        another_key = ec.generate_private_key(ec.SECP256R1())
        token = jwt.encode(
            _claims(),
            another_key,
            algorithm="ES256",
            headers={"kid": TEST_KEY_ID},
        )

        with pytest.raises(InvalidTokenError):
            await self._jwks_validator(test_config, jwks).validate(token)

    async def test_rejects_hs256_when_project_uses_jwks(
        self,
        test_config: Config,
        test_token: Any,
    ) -> None:
        """With JWKS, a token signed using the symmetric secret is invalid."""
        jwks, _ = self._jwks()
        token = test_token()

        with pytest.raises(InvalidTokenError):
            await self._jwks_validator(test_config, jwks).validate(token)
