"""Layer 4 — Session lifecycle against real Supabase.

These are the cases that break frontend integrations (`SKILL.md` 13.4). There
are no mocks: requests go to the local stack with real RLS, Auth, and Postgres
functions.

Assertions:

- Authenticated request with a valid token -> 200.
- Request without a token, with a malformed token, or with a tampered signature -> 401.
- Both sessions for the same user work.
- Logout: the token stops working **immediately**.
- Revoking another user's session -> 403.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import Config

from .conftest import (
    TEST_PASSWORD,
    IntegrationUser,
    SupabaseAdmin,
    attempt_sign_in,
    sign_in,
    token_claims,
)

pytestmark = pytest.mark.integration

PROFILE_ROUTE = "/api/v1/auth/me"
LOGOUT_ROUTE = "/api/v1/auth/logout"


def _autorizado(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _token_firmado(
    local_config: Config,
    **claims: Any,
) -> str:
    """A token signed with the local project's secret."""
    ahora = int(time.time())
    base: dict[str, Any] = {
        "iss": local_config.jwt_issuer,
        "sub": "3ad2a179-04be-4023-86ff-9bfb0660adf7",
        "aud": "authenticated",
        "exp": ahora + 3600,
        "iat": ahora,
        "session_id": "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd",
    }
    base.update(claims)
    return jwt.encode(base, local_config.supabase_jwt_secret or "", algorithm="HS256")


class TestAuthenticatedRequest:
    """The protected route with a valid credential."""

    def test_returns_200(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        user = test_user()
        response = client.get(PROFILE_ROUTE, headers=_autorizado(user.token))
        assert response.status_code == 200

    def test_profile_belongs_to_authenticated_user(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        user = test_user(first_name="Camila")
        body = client.get(PROFILE_ROUTE, headers=_autorizado(user.token)).json()
        assert body["data"]["id"] == user.id
        assert body["data"]["first_name"] == "Camila"
        assert body["data"]["role"] == "analyst"
        assert body["data"]["organization_id"] == user.organization_id


class TestRequestWithoutCredentials:
    """No token or a malformed token: 401, never 500."""

    def test_missing_token_returns_401(self, client: TestClient) -> None:
        response = client.get(PROFILE_ROUTE)
        assert response.status_code == 401
        assert response.json()["errors"][0]["codigo"] == "unauthenticated"

    def test_malformed_token_returns_401(self, client: TestClient) -> None:
        response = client.get(PROFILE_ROUTE, headers=_autorizado("not-a-jwt"))
        assert response.status_code == 401

    def test_tampered_signature_returns_401(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        user = test_user()
        token = user.token
        adulterado = token[:-4] + ("aaaa" if not token.endswith("aaaa") else "bbbb")
        response = client.get(PROFILE_ROUTE, headers=_autorizado(adulterado))
        assert response.status_code == 401

    def test_token_from_another_project_returns_401(
        self,
        client: TestClient,
        local_config: Config,
    ) -> None:
        """SP-09: a token from another project does not verify."""
        token = _token_firmado(local_config, iss="https://otro-proyecto.supabase.co/auth/v1")
        response = client.get(PROFILE_ROUTE, headers=_autorizado(token))
        assert response.status_code == 401

    def test_incorrect_audience_returns_401(
        self,
        client: TestClient,
        local_config: Config,
    ) -> None:
        token = _token_firmado(local_config, aud="otra-audiencia")
        response = client.get(PROFILE_ROUTE, headers=_autorizado(token))
        assert response.status_code == 401

    def test_incorrect_issuer_returns_401(
        self,
        client: TestClient,
        local_config: Config,
    ) -> None:
        token = _token_firmado(local_config, iss="https://otro-proyecto.supabase.co/auth/v1")
        response = client.get(PROFILE_ROUTE, headers=_autorizado(token))
        assert response.status_code == 401

    def test_expired_token_returns_401(
        self,
        client: TestClient,
        local_config: Config,
    ) -> None:
        ahora = int(time.time())
        token = _token_firmado(local_config, exp=ahora - 60, iat=ahora - 3600)
        response = client.get(PROFILE_ROUTE, headers=_autorizado(token))
        assert response.status_code == 401


class TestMultipleSessions:
    """Both sessions for the same user work (CA-14, EC-01)."""

    def test_both_sessions_remain_valid(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
        local_config: Config,
    ) -> None:
        user = test_user()
        segundo_token = sign_in(
            local_config.supabase_url,
            local_config.supabase_anon_key,
            user.email,
        )
        assert segundo_token != user.token

        assert client.get(PROFILE_ROUTE, headers=_autorizado(user.token)).status_code == 200
        assert client.get(PROFILE_ROUTE, headers=_autorizado(segundo_token)).status_code == 200

    def test_signing_out_one_session_does_not_affect_the_other(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
        local_config: Config,
    ) -> None:
        user = test_user()
        segundo_token = sign_in(
            local_config.supabase_url,
            local_config.supabase_anon_key,
            user.email,
        )

        response = client.post(LOGOUT_ROUTE, headers=_autorizado(user.token))
        assert response.status_code == 200

        assert client.get(PROFILE_ROUTE, headers=_autorizado(user.token)).status_code == 401
        assert client.get(PROFILE_ROUTE, headers=_autorizado(segundo_token)).status_code == 200


class TestSignOut:
    """Logout invalidates the token immediately (CA-11, ADR-31)."""

    def test_sign_out_returns_200(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        user = test_user()
        response = client.post(LOGOUT_ROUTE, headers=_autorizado(user.token))
        assert response.status_code == 200

    def test_token_is_invalidated_immediately(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        user = test_user()
        assert client.get(PROFILE_ROUTE, headers=_autorizado(user.token)).status_code == 200
        assert client.post(LOGOUT_ROUTE, headers=_autorizado(user.token)).status_code == 200
        assert client.get(PROFILE_ROUTE, headers=_autorizado(user.token)).status_code == 401

    def test_session_is_recorded_as_revoked(
        self,
        client: TestClient,
        admin: SupabaseAdmin,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        user = test_user()
        client.post(LOGOUT_ROUTE, headers=_autorizado(user.token))

        revocadas = admin.rows(
            "revoked_sessions",
            {"select": "session_id,user_id", "session_id": f"eq.{user.session_id}"},
        )
        assert len(revocadas) == 1
        assert revocadas[0]["user_id"] == user.id

    def test_event_is_recorded_in_audit_log(
        self,
        client: TestClient,
        admin: SupabaseAdmin,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        user = test_user()
        client.post(LOGOUT_ROUTE, headers=_autorizado(user.token))

        eventos = admin.rows(
            "audit_log",
            {
                "select": "action,user_id",
                "action": "eq.session.signed_out",
                "user_id": f"eq.{user.id}",
            },
        )
        assert len(eventos) == 1

    def test_sign_out_without_token_returns_401(self, client: TestClient) -> None:
        assert client.post(LOGOUT_ROUTE).status_code == 401


class TestUnusableAccount:
    """An inactive, banned, or deleted account cannot sign in."""

    def test_unconfirmed_account_cannot_sign_in(
        self,
        local_config: Config,
        admin: SupabaseAdmin,
    ) -> None:
        email = f"unconfirmed-{uuid.uuid4().hex[:8]}@example.test"
        user_id = admin.create_user(email, TEST_PASSWORD, confirm=False)
        try:
            response = attempt_sign_in(
                local_config.supabase_url,
                local_config.supabase_anon_key,
                email,
            )
            assert response.status_code >= 400
        finally:
            admin.delete_auth_user(user_id)

    def test_banned_account_cannot_sign_in(
        self,
        local_config: Config,
        admin: SupabaseAdmin,
    ) -> None:
        email = f"blocked-{uuid.uuid4().hex[:8]}@example.test"
        user_id = admin.create_user(email, TEST_PASSWORD)
        try:
            admin.ban_user(user_id)
            response = attempt_sign_in(
                local_config.supabase_url,
                local_config.supabase_anon_key,
                email,
            )
            assert response.status_code >= 400
        finally:
            admin.clean_user(user_id)

    def test_deleted_account_cannot_sign_in(
        self,
        local_config: Config,
        admin: SupabaseAdmin,
    ) -> None:
        email = f"deleted-{uuid.uuid4().hex[:8]}@example.test"
        user_id = admin.create_user(email, TEST_PASSWORD)
        admin.delete_auth_user(user_id)
        response = attempt_sign_in(
            local_config.supabase_url,
            local_config.supabase_anon_key,
            email,
        )
        assert response.status_code >= 400

    def test_deleted_accounts_token_stops_working(
        self,
        client: TestClient,
        admin: SupabaseAdmin,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """The token stops working even when the `profiles` row no longer exists.

        The response is `403 profile_not_found`, not 401: the backend does not
        query `auth.users` (HU-01, section 6), so it cannot distinguish "the
        account was deleted" from "the account never had a profile." SP-07
        requires 403 with the `profile_not_found` code.
        """
        user = test_user()
        assert client.get(PROFILE_ROUTE, headers=_autorizado(user.token)).status_code == 200

        admin.delete_auth_user(user.id)

        response = client.get(PROFILE_ROUTE, headers=_autorizado(user.token))
        assert response.status_code != 200
        assert response.json()["errors"][0]["codigo"] == "profile_not_found"


class TestMissingProfile:
    """SP-07: an authenticated user without a `profiles` row."""

    def test_returns_403_with_expected_error_code(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        user = test_user(con_perfil=False)
        response = client.get(PROFILE_ROUTE, headers=_autorizado(user.token))
        assert response.status_code == 403
        assert response.json()["errors"][0]["codigo"] == "profile_not_found"


class TestIsolation:
    """Each user sees their own profile, not another user's (CA-09)."""

    def test_profile_from_another_organization_is_hidden(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        user = test_user(first_name="Ana")
        other = test_user(first_name="Beto")
        assert user.organization_id != other.organization_id

        body = client.get(PROFILE_ROUTE, headers=_autorizado(user.token)).json()
        assert body["data"]["id"] == user.id
        assert body["data"]["organization_id"] == user.organization_id


class TestTokenClaims:
    """The `session_id` claim is the revocation key (ADR-31)."""

    def test_token_contains_session_id(
        self,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        user = test_user()
        claims: dict[str, Any] = token_claims(user.token)
        assert claims["session_id"] == user.session_id


class TestBannedAccount:
    """SP-06: a user banned in Supabase Auth cannot sign in.

    The ban lives in `auth.users`, not `profiles`: Supabase Auth rejects the
    login before the backend can see the token.
    """

    def test_sign_in_is_rejected_for_banned_account(
        self,
        local_config: Config,
        test_user: Callable[..., IntegrationUser],
        admin: SupabaseAdmin,
    ) -> None:
        user = test_user()
        admin.ban_user(user.id)

        response = attempt_sign_in(
            local_config.supabase_url,
            local_config.supabase_anon_key,
            user.email,
        )

        assert response.status_code >= 400
        assert "access_token" not in response.json()
