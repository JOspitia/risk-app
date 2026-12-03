"""The `revoke_session` guard against real Supabase.

Session ownership is checked by the **database**, not the backend: the Postgres
function compares the requested `session_id` with the caller's token claim and
the live session in `auth.sessions`.

Verified on 2026-11-27 against the local stack with migration 012 applied.
"""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Config

from .conftest import IntegrationUser

pytestmark = pytest.mark.integration

PROFILE_ROUTE = "/api/v1/auth/me"
EXPIRA_EN_LEJANO = "2099-01-01T00:00:00+00:00"


def _autorizado(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class TestRevokingAnotherUsersSession:
    """Cross-user access to another person's sessions is rejected."""

    def test_function_rejects_another_users_session(
        self,
        local_config: Config,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        atacante = test_user(first_name="Atacante")
        victima = test_user(first_name="Victima")

        with httpx.Client(
            base_url=f"{local_config.supabase_url}/rest/v1/",
            headers={"apikey": local_config.supabase_anon_key},
        ) as http:
            response = http.post(
                "rpc/revoke_session",
                json={
                    "p_session_id": victima.session_id,
                    "p_expires_at": EXPIRA_EN_LEJANO,
                },
                headers=_autorizado(atacante.token),
            )

        assert response.status_code == 403
        assert response.json()["code"] == "42501"

    def test_victims_session_remains_valid(
        self,
        client: TestClient,
        local_config: Config,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        atacante = test_user(first_name="Atacante")
        victima = test_user(first_name="Victima")

        with httpx.Client(
            base_url=f"{local_config.supabase_url}/rest/v1/",
            headers={"apikey": local_config.supabase_anon_key},
        ) as http:
            http.post(
                "rpc/revoke_session",
                json={
                    "p_session_id": victima.session_id,
                    "p_expires_at": EXPIRA_EN_LEJANO,
                },
                headers=_autorizado(atacante.token),
            )

        assert client.get(PROFILE_ROUTE, headers=_autorizado(victima.token)).status_code == 200

    def test_unknown_session_id_is_rejected(
        self,
        local_config: Config,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """A session that belongs to no one is not revoked."""
        atacante = test_user(first_name="Atacante")

        with httpx.Client(
            base_url=f"{local_config.supabase_url}/rest/v1/",
            headers={"apikey": local_config.supabase_anon_key},
        ) as http:
            response = http.post(
                "rpc/revoke_session",
                json={
                    "p_session_id": "00000000-0000-4000-8000-000000000000",
                    "p_expires_at": EXPIRA_EN_LEJANO,
                },
                headers=_autorizado(atacante.token),
            )

        assert response.status_code == 403
        assert response.json()["code"] == "42501"

    def test_session_cannot_be_revoked_without_token(
        self,
        local_config: Config,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """The migration 010 ACL remains in effect: `anon` cannot execute the function."""
        user = test_user()

        with httpx.Client(
            base_url=f"{local_config.supabase_url}/rest/v1/",
            headers={"apikey": local_config.supabase_anon_key},
        ) as http:
            response = http.post(
                "rpc/revoke_session",
                json={
                    "p_session_id": user.session_id,
                    "p_expires_at": EXPIRA_EN_LEJANO,
                },
            )

        assert response.status_code == 401


class TestDirectInsertion:
    """The insert policy also checks ownership."""

    def test_user_cannot_insert_another_users_revocation(
        self,
        local_config: Config,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """Without this guard, a user could invalidate someone else's token."""
        atacante = test_user(first_name="Atacante")
        victima = test_user(first_name="Victima")

        with httpx.Client(
            base_url=f"{local_config.supabase_url}/rest/v1/",
            headers={"apikey": local_config.supabase_anon_key},
        ) as http:
            response = http.post(
                "revoked_sessions",
                json={
                    "session_id": victima.session_id,
                    "user_id": atacante.id,
                    "expires_at": EXPIRA_EN_LEJANO,
                },
                headers=_autorizado(atacante.token),
            )

        assert response.status_code == 403

    def test_victims_session_remains_valid_after_direct_insert_attempt(
        self,
        client: TestClient,
        local_config: Config,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        atacante = test_user(first_name="Atacante")
        victima = test_user(first_name="Victima")

        with httpx.Client(
            base_url=f"{local_config.supabase_url}/rest/v1/",
            headers={"apikey": local_config.supabase_anon_key},
        ) as http:
            http.post(
                "revoked_sessions",
                json={
                    "session_id": victima.session_id,
                    "user_id": atacante.id,
                    "expires_at": EXPIRA_EN_LEJANO,
                },
                headers=_autorizado(atacante.token),
            )

        assert client.get(PROFILE_ROUTE, headers=_autorizado(victima.token)).status_code == 200
