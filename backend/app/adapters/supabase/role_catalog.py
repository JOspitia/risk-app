"""Role catalog and permission matrix output adapter.

Reading uses two queries: one for roles and one for the matrix. The catalog is
small (dozens of rows), so the adapter does not depend on PostgREST resolving
the nested resource.

Writes use **RPC functions**, not three requests: the role and its matrix are
written together or not at all. They are `security definer` with
`set row_security = off`, so they **check permissions in their own body**:
the function runs with its creator's privileges, and RLS does not apply.

The `roles` and `role_permissions` tables **have no write policy**: the
function is the only write path and also protects system roles (CA-09).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.columns import (
    ROLE_COLUMNS,
    ROLE_PERMISSION_COLUMNS,
)
from app.domain.entities.role import Role

ROLES_TABLE = "roles"
ROLE_PERMISSIONS_TABLE = "role_permissions"

# Database RPC functions that write to the catalog.
CREATE_ROLE_FUNCTION_NAME = "create_role"
UPDATE_ROLE_FUNCTION_NAME = "update_role"
DELETE_ROLE_FUNCTION_NAME = "delete_role"


class RoleCatalogRepositorySupabase:
    """Implement the role-catalog port through PostgREST."""

    def __init__(self, client: DataClient) -> None:
        self._client = client

    async def list(self) -> Sequence[Role]:
        """Return all roles and their permissions."""
        roles = await self._client.select(
            ROLES_TABLE,
            ROLE_COLUMNS,
            {},
            order="key.asc",
        )
        matrix = await self._client.select(
            ROLE_PERMISSIONS_TABLE,
            ROLE_PERMISSION_COLUMNS,
            {},
            order="role.asc,permission.asc",
        )
        return [_to_role(row, matrix) for row in roles]

    async def get(self, key: str) -> Role | None:
        """Return the role with this key, or `None` if it is absent."""
        rows = await self._client.select(
            ROLES_TABLE,
            ROLE_COLUMNS,
            {"key": f"eq.{key}"},
            limit=1,
        )
        if not rows:
            return None

        matrix = await self._client.select(
            ROLE_PERMISSIONS_TABLE,
            ROLE_PERMISSION_COLUMNS,
            {"role": f"eq.{key}"},
            order="permission.asc",
        )
        return _to_role(rows[0], matrix)

    async def create(self, role: Role) -> None:
        """Create the role and its matrix in one operation."""
        await self._client.call_rpc(
            CREATE_ROLE_FUNCTION_NAME,
            {
                "p_key": role.key,
                "p_name": role.name,
                "p_description": role.description,
                "p_permissions": list(role.permissions),
            },
        )

    async def update(self, role: Role) -> None:
        """Replace the role and its matrix in one operation."""
        await self._client.call_rpc(
            UPDATE_ROLE_FUNCTION_NAME,
            {
                "p_key": role.key,
                "p_name": role.name,
                "p_description": role.description,
                "p_permissions": list(role.permissions),
            },
        )

    async def delete(self, key: str) -> None:
        """Delete the role and its matrix."""
        await self._client.call_rpc(
            DELETE_ROLE_FUNCTION_NAME,
            {"p_key": key},
        )


def _to_role(row: dict[str, Any], matrix: list[dict[str, Any]]) -> Role:
    """Map a `roles` row and its matrix entries to a domain entity."""
    key = str(row["key"])
    return Role(
        key=key,
        name=str(row["name"]),
        description=_optional_text(row.get("description")),
        is_system=bool(row["is_system"]),
        permissions=tuple(
            str(permission["permission"]) for permission in matrix if str(permission["role"]) == key
        ),
    )


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text or None
