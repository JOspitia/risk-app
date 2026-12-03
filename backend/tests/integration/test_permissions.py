"""Integration tests for effective permissions against local Supabase.

Permission resolution happens in SQL: `public.my_permissions()`
reads the `role_permissions` matrix through the user's role in
`organization_members`. A repository mock would not detect a policy error or
malformed query, so these tests use the real database.

These tests verify:

1. Permissions come from the user's **role**, not the request (CA-06).
2. A **deactiveted** user has no permissions: relevant requests return 403
   (CA-05, SP-03).
3. A role that **grants nothing** resolves to an empty set: 403 and **never**
   500 (CA-08, SP-04).
4. A **new** role in the matrix resolves without deployment (CA-13).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator, Sequence

import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration

PERMISSIONS_ROUTE = "/api/v1/permissions"
ROLE_CATALOG_ROUTE = "/api/v1/roles"


def _authorized(token: str) -> dict[str, str]:
    """Return headers for an authenticated request."""
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def user_with_role(
    admin: SupabaseAdmin,
    test_user: Callable[..., IntegrationUser],
) -> Iterator[Callable[[Sequence[str]], IntegrationUser]]:
    """Create a user with a **new** matrix role and the given permissions.

    Create the role in `roles` and `role_permissions`. This covers CA-13: grant a
    permission without deploying code.

    Delete the membership, profile, and role afterward, in that order, because
    the profile and membership reference them.
    """
    created: list[tuple[IntegrationUser, str]] = []

    def _create(permissions: Sequence[str]) -> IntegrationUser:
        key = f"test_role_{uuid.uuid4().hex[:8]}"
        admin.insert("roles", {"key": key, "name": "Test role"})
        for permission in permissions:
            admin.insert("role_permissions", {"role": key, "permission": permission})
        user = test_user(role=key)
        created.append((user, key))
        return user

    yield _create

    for user, key in created:
        admin.delete("organization_members", {"user_id": f"eq.{user.id}"})
        admin.delete("profiles", {"id": f"eq.{user.id}"})
        admin.delete("role_permissions", {"role": f"eq.{key}"})
        admin.delete("roles", {"key": f"eq.{key}"})


class TestUserPermissions:
    """Effective permissions for the authenticated user."""

    def test_permissions_come_from_user_role_not_request(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """CA-06: the role comes from `organization_members`.

        Neither a query parameter nor a header changes the role. The user is an
        `analyst`, so their permissions are those of that role.
        """
        user = test_user(role="analyst")

        response = client.get(
            f"{PERMISSIONS_ROUTE}?role=admin",
            headers={**_authorized(user.token), "X-Role": "admin"},
        )

        assert response.status_code == 200
        permissions = response.json()["data"]["permissions"]
        assert "documents.view" in permissions
        assert "users.manage" not in permissions

    def test_deactivated_user_receives_403(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """CA-05 and SP-03: a deactiveted user cannot perform actions.

        The user is an `admin`, but deactivetion takes precedence over
        permissions. Return 403, never 500.
        """
        deactivated_user = test_user(role="admin", active=False)

        permissions = client.get(PERMISSIONS_ROUTE, headers=_authorized(deactivated_user.token))
        assert permissions.status_code == 403

        catalog = client.get(ROLE_CATALOG_ROUTE, headers=_authorized(deactivated_user.token))
        assert catalog.status_code == 403

    def test_role_without_permissions_is_denied_without_500(
        self,
        client: TestClient,
        user_with_role: Callable[[Sequence[str]], IntegrationUser],
    ) -> None:
        """CA-08 and SP-04: a role that grants nothing is denied with 403.

        The HU describes an **unknown** role, but the
        `organization_members.role -> roles(key)` foreign key prevents
        storing one. Instead, assign an existing role with no matrix entries.
        For the resolver, these are **equivalent**: the join with
        `role_permissions` returns no rows, so the set is empty. Never return 500.
        """
        user = user_with_role([])

        permissions = client.get(PERMISSIONS_ROUTE, headers=_authorized(user.token))
        assert permissions.status_code == 200
        assert permissions.json()["data"]["permissions"] == []

        catalog = client.get(ROLE_CATALOG_ROUTE, headers=_authorized(user.token))
        assert catalog.status_code == 403
        assert catalog.json()["errors"][0]["code"] == "forbidden"

    def test_new_role_is_resolved_without_deployment(
        self,
        client: TestClient,
        user_with_role: Callable[[Sequence[str]], IntegrationUser],
    ) -> None:
        """CA-13: a role added to the matrix resolves without deployment.

        Grant `templates.edit` to a new role in the matrix; the user receives
        the permission without changing any application code.
        """
        user = user_with_role(["templates.edit"])

        response = client.get(PERMISSIONS_ROUTE, headers=_authorized(user.token))

        assert response.status_code == 200
        assert response.json()["data"]["permissions"] == ["templates.edit"]
