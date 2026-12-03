"""Contract tests for the test-user seeders; all HTTP calls are mocked."""

from __future__ import annotations

import json

import httpx
from scripts import bootstrap_admin, seed_users

USER_ID = "00000000-0000-0000-0000-000000000001"
ORG_ID = "00000000-0000-0000-0000-000000000002"


def test_seed_helpers_use_english_schema_and_idempotent_profile_upsert() -> None:
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("/organizations") and request.method == "GET":
            return httpx.Response(200, json=[{"id": ORG_ID}])
        if request.url.path.endswith("/profiles") and request.method == "POST":
            return httpx.Response(204)
        if request.url.path.endswith("/organization_members"):
            return httpx.Response(204)
        if request.url.path.endswith("/roles"):
            return httpx.Response(200, json=[{"key": "admin"}, {"key": "analyst"}])
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        assert seed_users._get_matrix_roles(client, "https://example.test", "service") == [
            "admin",
            "analyst",
        ]
        organization_id = bootstrap_admin._upsert_organization(
            client, "https://example.test", "service", "Validation Team"
        )
        bootstrap_admin._upsert_profile(
            client,
            "https://example.test",
            "service",
            USER_ID,
            "admin@example.test",
            "Admin",
            "Test",
            None,
            organization_id=organization_id,
        )
        bootstrap_admin._upsert_membership(
            client, "https://example.test", "service", organization_id, USER_ID
        )

    roles_request, organization_request, profile_request, member_request = requests
    assert roles_request.url.params["select"] == "key"
    assert organization_request.url.path.endswith("/organizations")
    assert organization_request.url.params["name"] == "eq.Validation Team"
    assert profile_request.url.path.endswith("/profiles")
    assert profile_request.url.params["on_conflict"] == "id"
    assert "resolution=merge-duplicates" in profile_request.headers["Prefer"]
    profile = json.loads(profile_request.content)
    assert profile["role"] == "admin"
    assert profile["email"] == "admin@example.test"
    assert profile["organization_id"] == ORG_ID
    assert {"first_name", "last_name", "second_last_name", "active"} <= profile.keys()
    member = json.loads(member_request.content)
    assert member == {"organization_id": ORG_ID, "user_id": USER_ID, "role": "admin"}


def test_bootstrap_updates_existing_auth_user_without_creating_a_duplicate() -> None:
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "GET":
            return httpx.Response(
                200,
                json={"users": [{"id": USER_ID, "email": "Admin@example.test"}]},
            )
        return httpx.Response(200, json={})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        user_id, created = bootstrap_admin._create_or_update_user(
            client,
            "https://example.test",
            "service",
            "admin@example.test",
            "temporary",
        )

    assert user_id == USER_ID
    assert created is False
    assert [request.method for request in requests] == ["GET", "PUT"]
    assert requests[0].url.path.endswith("/auth/v1/admin/users")
    assert json.loads(requests[1].content) == {
        "password": "temporary",
        "email_confirm": True,
    }


def test_seed_creates_matrix_and_anonymous_inactive_and_blocked_accounts(monkeypatch) -> None:
    roles = [{"key": "admin"}, {"key": "analyst"}, {"key": "auditor"}]
    seen: list[httpx.Request] = []
    next_id = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal next_id
        seen.append(request)
        path = request.url.path
        if path.endswith("/auth/v1/admin/users") and request.method == "GET":
            return httpx.Response(200, json={"users": []})
        if path.endswith("/auth/v1/admin/users") and request.method == "POST":
            next_id += 1
            return httpx.Response(201, json={"id": f"00000000-0000-0000-0000-{next_id:012d}"})
        if "/auth/v1/admin/users/" in path and request.method == "PUT":
            return httpx.Response(200, json={})
        if path.endswith("/organizations") and request.method == "GET":
            return httpx.Response(200, json=[])
        if path.endswith("/organizations") and request.method == "POST":
            return httpx.Response(201, json=[{"id": ORG_ID}])
        if path.endswith("/roles"):
            return httpx.Response(200, json=roles)
        if path.endswith("/profiles") and request.method == "POST":
            return httpx.Response(201)
        if path.endswith("/profiles") and request.method == "DELETE":
            return httpx.Response(204)
        if path.endswith("/organization_members"):
            return httpx.Response(204)
        return httpx.Response(404, json={"path": path})

    real_client = httpx.Client
    monkeypatch.setattr(
        seed_users.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(respond), **kwargs),
    )
    monkeypatch.setattr(
        seed_users,
        "get_config",
        lambda: type(
            "Config",
            (),
            {
                "supabase_url": "https://example.test",
                "supabase_service_role_key": "service",
            },
        )(),
    )

    seeded = seed_users.run("Validation Team", "temporary")

    assert len(seeded) == 6
    profile_writes = [
        json.loads(request.content)
        for request in seen
        if request.url.path.endswith("/profiles") and request.method == "POST"
    ]
    assert [row["role"] for row in profile_writes] == [
        "admin",
        "analyst",
        "auditor",
        "analyst",
        "analyst",
    ]
    assert [row["email"] for row in profile_writes[-2:]] == [
        seed_users.INACTIVE_EMAIL,
        seed_users.BLOCKED_EMAIL,
    ]
    assert profile_writes[-2]["active"] is False
    assert profile_writes[-1]["active"] is True
    assert all(row["organization_id"] == ORG_ID for row in profile_writes)
    assert any(
        request.method == "DELETE" and request.url.path.endswith("/profiles") for request in seen
    )
    assert any(
        request.method == "PUT" and json.loads(request.content) == {"ban_duration": "876000h"}
        for request in seen
    )
    assert {user.email for user in seeded} >= {
        "administrator@example.test",
        "analyst@example.test",
        "auditor@example.test",
        seed_users.ANONYMOUS_EMAIL,
        seed_users.INACTIVE_EMAIL,
        seed_users.BLOCKED_EMAIL,
    }
