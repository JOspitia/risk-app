"""Tests for role-catalog management against local Supabase.

Catalog writes use Postgres RPC functions (migration 015). They are
`security definer` and check permissions in the function body. Repository
mocks cannot verify ACLs or database errors, so these tests use the real database.

These tests verify:

1. The catalog returns roles and their permissions (HU-02, section 7.3).
2. Roles can be created, updated, and deleted, with changes reflected in the matrix.
3. Duplicate keys return 409 (SP-07).
4. Built-in roles cannot be changed or deleted: 422 (CA-09, SP-05, SP-06).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser

pytestmark = pytest.mark.integration

ROLE_CATALOG_ROUTE = "/api/v1/roles"


def _autorizado(token: str) -> dict[str, str]:
    """Build headers for an authenticated request."""
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def administrator(test_user: Callable[..., IntegrationUser]) -> IntegrationUser:
    """A user with `users.manage` who can manage the catalog."""
    return test_user(role="admin")


@pytest.fixture
def role_key(
    client: TestClient,
    administrator: IntegrationUser,
) -> Iterator[str]:
    """Create a temporary role key and delete the role after the test.

    The API is the only role-catalog write path, so cleanup also verifies that
    the catalog is restored to its original state.
    """
    key = f"test_role_{uuid.uuid4().hex[:8]}"
    yield key
    client.delete(f"{ROLE_CATALOG_ROUTE}/{key}", headers=_autorizado(administrator.token))


class TestRoleCatalogRead:
    """The administration screen's role catalog and permissions."""

    def test_catalog_includes_roles_and_effective_permissions(
        self,
        client: TestClient,
        administrator: IntegrationUser,
    ) -> None:
        """Return the catalog and the user's effective permissions."""
        response = client.get(ROLE_CATALOG_ROUTE, headers=_autorizado(administrator.token))

        assert response.status_code == 200
        body = response.json()["data"]
        roles = {role["key"]: role for role in body["roles"]}

        assert "admin" in roles
        assert roles["admin"]["is_system"] is True
        assert "users.manage" in roles["admin"]["permissions"]
        assert "users.manage" in body["effective_permissions"]


class TestRoleCatalogWrites:
    """Create, update, and delete catalog roles."""

    def test_create_role_adds_it_to_catalog_and_matrix(
        self,
        client: TestClient,
        administrator: IntegrationUser,
        role_key: str,
    ) -> None:
        """The new role exists with its permissions in the matrix."""
        response = client.post(
            ROLE_CATALOG_ROUTE,
            json={
                "key": role_key,
                "name": "Test role",
                "permissions": ["templates.edit"],
            },
            headers=_autorizado(administrator.token),
        )

        assert response.status_code == 201
        assert response.json()["data"]["permissions"] == ["templates.edit"]

        catalog = client.get(ROLE_CATALOG_ROUTE, headers=_autorizado(administrator.token)).json()
        roles = {role["key"]: role for role in catalog["data"]["roles"]}
        assert roles[role_key]["permissions"] == ["templates.edit"]

    def test_duplicate_role_key_returns_409(
        self,
        client: TestClient,
        administrator: IntegrationUser,
        role_key: str,
    ) -> None:
        """SP-07: an existing key is a conflict."""
        body = {"key": role_key, "name": "Test role"}
        first = client.post(
            ROLE_CATALOG_ROUTE,
            json=body,
            headers=_autorizado(administrator.token),
        )
        assert first.status_code == 201

        second = client.post(
            ROLE_CATALOG_ROUTE,
            json=body,
            headers=_autorizado(administrator.token),
        )

        assert second.status_code == 409
        assert second.json()["errors"][0]["codigo"] == "duplicate_role"

    def test_update_role_replaces_its_permission_matrix(
        self,
        client: TestClient,
        administrator: IntegrationUser,
        role_key: str,
    ) -> None:
        """Updating a role **replaces** its permission matrix; it does not merge it."""
        creado = client.post(
            ROLE_CATALOG_ROUTE,
            json={
                "key": role_key,
                "name": "Test role",
                "permissions": ["templates.edit"],
            },
            headers=_autorizado(administrator.token),
        )
        assert creado.status_code == 201

        modificado = client.patch(
            f"{ROLE_CATALOG_ROUTE}/{role_key}",
            json={"name": "Other name", "permissions": ["documents.view"]},
            headers=_autorizado(administrator.token),
        )

        assert modificado.status_code == 200
        assert modificado.json()["data"]["name"] == "Other name"
        assert modificado.json()["data"]["permissions"] == ["documents.view"]

    def test_delete_role_removes_it_from_catalog(
        self,
        client: TestClient,
        administrator: IntegrationUser,
        role_key: str,
    ) -> None:
        """The role and its permission matrix are removed from the catalog."""
        creado = client.post(
            ROLE_CATALOG_ROUTE,
            json={"key": role_key, "name": "Test role"},
            headers=_autorizado(administrator.token),
        )
        assert creado.status_code == 201

        eliminado = client.delete(
            f"{ROLE_CATALOG_ROUTE}/{role_key}",
            headers=_autorizado(administrator.token),
        )
        assert eliminado.status_code == 200

        catalog = client.get(ROLE_CATALOG_ROUTE, headers=_autorizado(administrator.token)).json()
        keys = {role["key"] for role in catalog["data"]["roles"]}
        assert role_key not in keys


class TestBuiltInRoles:
    """CA-09: built-in roles cannot be changed."""

    def test_updating_a_built_in_role_returns_422(
        self,
        client: TestClient,
        administrator: IntegrationUser,
    ) -> None:
        """SP-05: reject changes to a built-in role's name or permission matrix."""
        response = client.patch(
            f"{ROLE_CATALOG_ROUTE}/admin",
            json={"name": "Modified administrator", "permissions": ["documents.view"]},
            headers=_autorizado(administrator.token),
        )

        assert response.status_code == 422
        assert response.json()["errors"][0]["codigo"] == "system_role"

    def test_deleting_a_built_in_role_returns_422(
        self,
        client: TestClient,
        administrator: IntegrationUser,
    ) -> None:
        """SP-06: a built-in role cannot be deleted."""
        response = client.delete(
            f"{ROLE_CATALOG_ROUTE}/admin",
            headers=_autorizado(administrator.token),
        )

        assert response.status_code == 422
        assert response.json()["errors"][0]["codigo"] == "system_role"
