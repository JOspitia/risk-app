"""Shared fixtures for tests against a real Supabase instance.

Layer 4 of `SKILL.md` 13 (session lifecycle) is meaningful only against the
real database: RLS, Auth, and Postgres functions are not simulated. A
repository mock would detect neither a policy error nor a malformed query.

These tests therefore require the local stack to be running and the environment
variables to be set. **Keys are never written to repository files**: they are
read from the environment and passed through the command.

The environment is captured **when this module is imported**, before
`tests/conftest.py` clears the variables for the rest of the suite.

Supabase is accessed over HTTP rather than through the SDK: the SDK creates
internal clients that it does not let us close, and `pyproject.toml` treats
warnings as errors. More importantly, the backend path is what matters: HTTP
requests carrying the user's JWT.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.main import create_app

from .test_smtp_server import SMTPTestServer

REQUIRED_ENV_VARS = (
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "SUPABASE_JWT_SECRET",
)

ENVIRONMENT = {variable: os.environ.get(variable) for variable in REQUIRED_ENV_VARS}

TEST_PASSWORD = "SecureTest123!"


@dataclass
class IntegrationUser:
    """A real Supabase Auth user, with a profile and session."""

    id: str
    email: str
    organization_id: str
    token: str
    session_id: str


class SupabaseAdmin:
    """Administrative operations against the Supabase API.

    The service key is used **only** here: to create and delete test users.
    No end-user request goes through this client (CA-08).
    """

    def __init__(self, url: str, key: str) -> None:
        self._url = url.rstrip("/")
        self._http = httpx.Client(
            base_url=f"{self._url}/",
            headers={"apikey": key, "Authorization": f"Bearer {key}"},
            timeout=30.0,
        )

    def close(self) -> None:
        self._http.close()

    def create_user(self, email: str, key: str, confirm: bool = True) -> str:
        response = self._http.post(
            "auth/v1/admin/users",
            json={"email": email, "password": key, "email_confirm": confirm},
        )
        response.raise_for_status()
        return str(response.json()["id"])

    def ban_user(self, user_id: str, hours: int = 876_000) -> None:
        response = self._http.put(
            f"auth/v1/admin/users/{user_id}",
            json={"ban_duration": f"{hours}h"},
        )
        response.raise_for_status()

    def delete_auth_user(self, user_id: str) -> None:
        """Delete the Auth user.

        GoTrue performs a **soft delete**: the `auth.users` row remains, so the
        cascade to `profiles` does not happen. The profile row is deleted
        separately by `clean_user`.
        """
        response = self._http.delete(f"auth/v1/admin/users/{user_id}")
        if response.status_code != 404:
            response.raise_for_status()

    def clean_user(self, user_id: str) -> None:
        """Remove all traces of the test user from the database.

        The profile is deleted manually because Auth's soft delete does not
        trigger the cascade, and `profiles.organization_id` does not allow
        `on delete cascade`: the organization cannot be deleted while the
        profile exists.

        The same applies to the audit log: `audit_log.organization_id` does not
        allow `on delete cascade`, so the user's rows block deletion of the
        organization.
        """
        documents = self.rows(
            "documents",
            {"user_id": f"eq.{user_id}", "select": "id,file_path"},
        )
        for document in documents:
            path = document.get("file_path")
            if path:
                response = self._http.request(
                    "DELETE",
                    "storage/v1/object/documents",
                    json={"prefixes": [path]},
                )
                if response.status_code != 404:
                    response.raise_for_status()
        self.delete("documents", {"user_id": f"eq.{user_id}"})
        self.delete("audit_log", {"user_id": f"eq.{user_id}"})
        self.delete("revoked_sessions", {"user_id": f"eq.{user_id}"})
        self.delete("model_configurations", {"user_id": f"eq.{user_id}"})
        self.delete("profiles", {"id": f"eq.{user_id}"})
        self.delete("organization_members", {"user_id": f"eq.{user_id}"})
        self.delete_auth_user(user_id)

    def insert(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        response = self._http.post(
            f"rest/v1/{table}",
            json=row,
            headers={"Prefer": "return=representation"},
        )
        response.raise_for_status()
        return dict(response.json()[0])

    def rows(self, table: str, filters: dict[str, str]) -> list[dict[str, Any]]:
        response = self._http.get(f"rest/v1/{table}", params=filters)
        response.raise_for_status()
        return list(response.json())

    def delete(self, table: str, filters: dict[str, str]) -> None:
        response = self._http.delete(f"rest/v1/{table}", params=filters)
        response.raise_for_status()

    def update(self, table: str, filters: dict[str, str], changes: dict[str, Any]) -> None:
        response = self._http.patch(
            f"rest/v1/{table}",
            params=filters,
            json=changes,
            headers={"Prefer": "return=representation"},
        )
        response.raise_for_status()


def attempt_sign_in(
    url: str,
    anon_key: str,
    email: str,
    key: str = TEST_PASSWORD,
) -> httpx.Response:
    """Sign in through Supabase's SDK endpoint, as the browser does."""
    return httpx.post(
        f"{url.rstrip('/')}/auth/v1/token",
        params={"grant_type": "password"},
        json={"email": email, "password": key},
        headers={"apikey": anon_key},
        timeout=30.0,
    )


def sign_in(
    url: str,
    anon_key: str,
    email: str,
    key: str = TEST_PASSWORD,
) -> str:
    """Return the session's access token."""
    response = attempt_sign_in(url, anon_key, email, key)
    response.raise_for_status()
    return str(response.json()["access_token"])


@pytest.fixture(scope="session")
def smtp_server() -> Iterator[SMTPTestServer]:
    """The session mailbox: a minimal SMTP server on an available port.

    The email adapter uses real SMTP through `smtplib`: the test checks the
    message that **arrives**, not just the one that was composed.
    """
    server = SMTPTestServer()
    yield server
    server.close()


@pytest.fixture(scope="session")
def local_config(smtp_server: SMTPTestServer) -> Config:
    """Configuration for the local stack.

    Without these variables, tests are **skipped**, not failed: a suite that
    fails because the local stack is not running produces noisy results.
    """
    missing = [variable for variable, value in ENVIRONMENT.items() if not value]
    if missing:
        pytest.skip(
            "Missing local Supabase environment variables: " + ", ".join(missing),
        )
    return Config(
        supabase_url=ENVIRONMENT["SUPABASE_URL"] or "",
        supabase_anon_key=ENVIRONMENT["SUPABASE_ANON_KEY"] or "",
        supabase_service_role_key=ENVIRONMENT["SUPABASE_SERVICE_ROLE_KEY"] or "",
        supabase_jwt_secret=ENVIRONMENT["SUPABASE_JWT_SECRET"],
        email_smtp_host="127.0.0.1",
        email_smtp_port=smtp_server.port,
    )


@pytest.fixture(scope="session")
def admin(local_config: Config) -> Iterator[SupabaseAdmin]:
    """The admin client, used only to create and delete test users."""
    client = SupabaseAdmin(
        local_config.supabase_url,
        local_config.supabase_service_role_key,
    )
    yield client
    client.close()


@pytest.fixture(scope="session")
def test_user(
    admin: SupabaseAdmin,
    local_config: Config,
) -> Iterator[Callable[..., IntegrationUser]]:
    """Create real users with a profile and membership, then delete them."""
    users: list[str] = []
    organizations: list[str] = []

    def _create(
        first_name: str = "Ana",
        active: bool = True,
        with_profile: bool = True,
        with_membership: bool = True,
        second_last_name: str | None = "Integration",
        role: str = "analyst",
        organization_id: str | None = None,
    ) -> IntegrationUser:
        """Create a test user.

        `organization_id` places the user in an existing organization. By
        default, each user gets a new organization; some tests need two people
        **on the same team** (ADR-33).
        """
        email = f"test-{uuid.uuid4().hex[:10]}@example.test"
        user_id = admin.create_user(email, TEST_PASSWORD)
        users.append(user_id)

        if organization_id is None:
            organization = admin.insert(
                "organizations",
                {"name": f"Team {first_name}"},
            )
            organization_id = str(organization["id"])
            organizations.append(organization_id)

        if with_profile:
            admin.insert(
                "profiles",
                {
                    "id": user_id,
                    "first_name": first_name,
                    "last_name": "Test",
                    "second_last_name": second_last_name,
                    "display_name": f"{first_name} Integration Test",
                    "email": email,
                    "role": role,
                    "organization_id": organization_id,
                    "must_change_password": False,
                    "active": active,
                },
            )
        if with_membership:
            admin.insert(
                "organization_members",
                {
                    "organization_id": organization_id,
                    "user_id": user_id,
                    "role": role,
                },
            )

        token = sign_in(local_config.supabase_url, local_config.supabase_anon_key, email)
        claims = token_claims(token)
        return IntegrationUser(
            id=user_id,
            email=email,
            organization_id=organization_id,
            token=token,
            session_id=str(claims["session_id"]),
        )

    yield _create

    for user_id in users:
        admin.clean_user(user_id)
    if organizations:
        # Engine configuration belongs to the organization and does not allow
        # `on delete cascade`, so its rows block deletion. PostgREST limits URL
        # length, so cleanup is paginated in small batches.
        for start in range(0, len(organizations), 40):
            batch = organizations[start : start + 40]
            filter_expression = f"in.({','.join(batch)})"
            admin.delete("model_configurations", {"organization_id": filter_expression})
            admin.delete("organizations", {"id": filter_expression})


@pytest.fixture
def client(local_config: Config) -> Iterator[TestClient]:
    """The real application, connected to local Supabase."""
    with TestClient(create_app(config=local_config)) as http_client:
        yield http_client


def token_claims(token: str) -> dict[str, Any]:
    """Return a token's unverified claims for building tests."""
    return dict(jwt.decode(token, options={"verify_signature": False}))


def update_profile(
    url: str,
    anon_key: str,
    token: str,
    user_id: str,
    changes: dict[str, Any],
) -> httpx.Response:
    """Update `profiles` using the user's own JWT.

    This is the frontend's path: PostgREST with the user's token, not the
    service key. Therefore RLS, rather than Python code, decides whether the
    update is allowed.
    """
    return httpx.patch(
        f"{url.rstrip('/')}/rest/v1/profiles",
        params={"id": f"eq.{user_id}"},
        json=changes,
        headers={
            "apikey": anon_key,
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        timeout=30.0,
    )
