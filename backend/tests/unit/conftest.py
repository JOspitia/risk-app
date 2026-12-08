"""Shared fixtures for unit tests.

No unit test opens a socket. The HTTP client is intercepted with
`httpx.MockTransport`, and tokens are signed with the real library: tests
exercise the code, not the network.

The database is also fake, but this is **not a repository mock**: it is an HTTP
transport mock. The repository, row mapping, and queries run for real against
the rows returned by the fake database. A repository mock would not detect a
malformed `select`, which is exactly the kind of failure that layer 5 of
`SKILL.md` 13 is meant to catch.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.main import create_app

TEST_SECRET = "test-secret-used-to-sign-the-tokens-of-the-test-suite"
TEST_URL = "https://example.supabase.co"
TEST_ISSUER = f"{TEST_URL}/auth/v1"
AUDIENCE = "authenticated"

USER_ID = "3ad2a179-04be-4023-86ff-9bfb0660adf7"
ORGANIZATION_ID = "c41a0000-0000-4000-8000-000000000001"
SESSION_ID = "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd"

TEST_PROFILE: dict[str, Any] = {
    "id": USER_ID,
    "first_name": "Ana",
    "last_name": "Restrepo",
    "second_last_name": "Duque",
    "display_name": "Ana Restrepo Duque",
    "email": "ana@example.co",
    "role": "analyst",
    "organization_id": ORGANIZATION_ID,
    "must_change_password": False,
    "active": True,
}

TEST_MEMBERSHIP: dict[str, Any] = {
    "organization_id": ORGANIZATION_ID,
    "user_id": USER_ID,
    "role": "analyst",
}

# Permissions resolved by the database for the test user. This is the
# `analyst` role matrix (migration 003); `public.get_effective_permissions()`
# resolves them, not application code.
TEST_PERMISSIONS: list[str] = [
    "documents.view",
    "documents.analyze",
    "documents.delete",
    "documents.share",
    "files.download",
    "files.delete",
    "templates.view",
    "model_configuration.view",
    "model_configuration.edit",
    "risks.manage",
]


@dataclass
class FakeDatabase:
    """Rows returned by the database and requests sent to it."""

    profile: dict[str, Any] | None = field(default_factory=lambda: dict(TEST_PROFILE))
    membership: dict[str, Any] | None = field(default_factory=lambda: dict(TEST_MEMBERSHIP))
    organizations: dict[str, str] = field(default_factory=dict)
    # Effective permissions resolved by the database for the test user.
    permissions: list[str] = field(default_factory=lambda: list(TEST_PERMISSIONS))
    revoked_sessions: list[dict[str, Any]] = field(default_factory=list)
    revocations: list[dict[str, Any]] = field(default_factory=list)
    audit: list[dict[str, Any]] = field(default_factory=list)
    requests: list[httpx.Request] = field(default_factory=list)
    # The `public.health` view. `None` simulates that the migration has not yet
    # been applied: PostgREST returns 404, as it does in reality.
    health_rows: list[dict[str, Any]] | None = field(
        default_factory=lambda: [{"roles_loaded": 3, "permissions_loaded": 14}]
    )
    # Updates requested for `profiles`.
    profile_changes: list[dict[str, Any]] = field(default_factory=list)
    # `model_configurations` rows: one per scope, as in the database.
    configurations: list[dict[str, Any]] = field(default_factory=list)
    # Configuration saves and personal-configuration deletions.
    configuration_saves: list[dict[str, Any]] = field(default_factory=list)
    configuration_deletions: list[dict[str, Any]] = field(default_factory=list)
    # When True, the database does not respond: simulate Supabase being unavailable.
    down: bool = False

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path

        if self.down:
            raise httpx.ConnectError("the database does not respond", request=request)

        if path.endswith("/profiles"):
            if request.method == "PATCH":
                self.profile_changes.append(
                    {"filters": dict(request.url.params), "body": _body(request)}
                )
                return httpx.Response(204)
            return _json([self.profile] if self.profile else [])
        if path.endswith("/organization_members"):
            return _json([self.membership] if self.membership else [])
        if path.endswith("/organizations"):
            organization_id = request.url.params.get("id", "").removeprefix("eq.")
            name = self.organizations.get(organization_id)
            return _json([{"name": name}] if name is not None else [])
        if path.endswith("/revoked_sessions"):
            return _json(self.revoked_sessions)
        if path.endswith("/health"):
            if self.health_rows is None:
                return httpx.Response(
                    404,
                    json={
                        "code": "PGRST205",
                        "message": "Could not find the table 'public.health'",
                    },
                )
            return _json(self.health_rows)
        if path.endswith("/rpc/revoke_session"):
            self.revocations.append(_body(request))
            return httpx.Response(204)
        if path.endswith("/rpc/my_permissions"):
            return _json(self.permissions)
        if path.endswith("/rpc/save_model_configuration"):
            body = _body(request)
            self.configuration_saves.append(body)
            self._save_configuration(body)
            return httpx.Response(204)
        if path.endswith("/rpc/delete_model_configuration"):
            self.configuration_deletions.append(_body(request))
            self.configurations = [
                row
                for row in self.configurations
                if not (row["scope"] == "user" and row.get("user_id") == USER_ID)
            ]
            return httpx.Response(204)
        if path.endswith("/model_configurations"):
            return _json(_filter(self.configurations, dict(request.url.params)))
        if path.endswith("/audit_log"):
            self.audit.append(_body(request))
            return httpx.Response(201)
        return httpx.Response(404, json={"code": "PGRST205", "message": "unknown route"})

    def _save_configuration(self, body: dict[str, Any]) -> None:
        """Emulate the database `upsert`: one row per scope.

        An existing row in that scope is **updated**: no one can have two
        personal configurations (HU-04, section 6).
        """
        scope = str(body["p_scope"])
        column = "user_id" if scope == "user" else "organization_id"
        parameter = "p_user_id" if scope == "user" else "p_organization_id"
        value = body.get(parameter)
        row = {
            "user_id": body.get("p_user_id"),
            "organization_id": body.get("p_organization_id"),
            "scope": scope,
            "model": body["p_model"],
            "execution_mode": body["p_execution_mode"],
            "chunk_size_pages": body["p_chunk_size_pages"],
            "overlap_pages": body["p_overlap_pages"],
            "context_window": body["p_context_window"],
            "temperature": body["p_temperature"],
        }
        for index, existing in enumerate(self.configurations):
            if existing["scope"] == scope and existing.get(column) == value:
                self.configurations[index] = row
                return
        self.configurations.append(row)


def _filter(rows: list[dict[str, Any]], params: dict[str, str]) -> list[dict[str, Any]]:
    """Apply the PostgREST filters used by the repository: `eq.` and `is.null`."""
    result = rows
    for name, value in params.items():
        if name in {"select", "limit", "order"}:
            continue
        if value.startswith("eq."):
            expected = value[len("eq.") :]
            result = [row for row in result if str(row.get(name)) == expected]
        elif value == "is.null":
            result = [row for row in result if row.get(name) is None]
    return result


def _json(body: Any) -> httpx.Response:
    return httpx.Response(200, json=body)


def _body(request: httpx.Request) -> dict[str, Any]:
    return json.loads(request.content.decode("utf-8") or "{}")


@pytest.fixture
def test_config() -> Config:
    """Build the process configuration directly.

    `tests/conftest.py` clears environment variables, so each test builds its
    `Config` directly, as `test_health.py` does.
    """
    return Config(
        supabase_url=TEST_URL,
        supabase_anon_key="pub",
        supabase_service_role_key="srv",
        supabase_jwt_secret=TEST_SECRET,
    )


@pytest.fixture
def test_secret() -> str:
    """Return the secret used to sign test tokens.

    PyJWT warns when an HMAC key is shorter than 32 bytes, and `pyproject.toml`
    treats warnings as errors, so the test key is intentionally long.
    """
    return TEST_SECRET


@pytest.fixture
def test_token() -> Callable[..., str]:
    """Sign a token with the test secret; claims can be overridden."""

    def _create(**overrides: Any) -> str:
        now = int(time.time())
        claims: dict[str, Any] = {
            "iss": TEST_ISSUER,
            "sub": USER_ID,
            "aud": AUDIENCE,
            "exp": now + 3600,
            "iat": now,
            "session_id": SESSION_ID,
            "email": "ana@example.co",
            "role": "authenticated",
        }
        claims.update(overrides)
        return jwt.encode(claims, TEST_SECRET, algorithm="HS256")

    return _create


@pytest.fixture
def database() -> FakeDatabase:
    return FakeDatabase()


@pytest.fixture
def client(database: FakeDatabase, test_config: Config) -> Iterator[TestClient]:
    """The real application with its HTTP transport intercepted."""
    http = httpx.AsyncClient(
        base_url=f"{TEST_URL}/rest/v1/",
        headers={"apikey": test_config.supabase_anon_key},
        transport=httpx.MockTransport(database.handle),
    )
    with TestClient(create_app(config=test_config, http_client=http)) as http_client:
        yield http_client
