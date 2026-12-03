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

TABLA_ROLES = "roles"
TABLA_ROL_PERMISOS = "role_permissions"

# Database RPC functions that write to the catalog.
NOMBE_FUNCION_CREAR_ROL = "create_role"
NOMBE_FUNCION_ACTUALIZAR_ROL = "update_role"
NOMBE_FUNCION_ELIMINAR_ROL = "delete_role"


class CatalogoRolesRepositorySupabase:
    """Implement the role-catalog port through PostgREST."""

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def list(self) -> Sequence[Role]:
        """Return all roles and their permissions."""
        roles = await self._cliente.seleccionar(
            TABLA_ROLES,
            ROLE_COLUMNS,
            {},
            orden="key.asc",
        )
        matriz = await self._cliente.seleccionar(
            TABLA_ROL_PERMISOS,
            ROLE_PERMISSION_COLUMNS,
            {},
            orden="role.asc,permission.asc",
        )
        return [_a_rol(row, matriz) for row in roles]

    async def get(self, key: str) -> Role | None:
        """Return the role with this key, or `None` if it is absent."""
        rows = await self._cliente.seleccionar(
            TABLA_ROLES,
            ROLE_COLUMNS,
            {"key": f"eq.{key}"},
            limite=1,
        )
        if not rows:
            return None

        matriz = await self._cliente.seleccionar(
            TABLA_ROL_PERMISOS,
            ROLE_PERMISSION_COLUMNS,
            {"role": f"eq.{key}"},
            orden="permission.asc",
        )
        return _a_rol(rows[0], matriz)

    async def create(self, role: Role) -> None:
        """Create the role and its matrix in one operation."""
        await self._cliente.llamar_rpc(
            NOMBE_FUNCION_CREAR_ROL,
            {
                "p_key": role.key,
                "p_name": role.name,
                "p_description": role.description,
                "p_permissions": list(role.permissions),
            },
        )

    async def update(self, role: Role) -> None:
        """Replace the role and its matrix in one operation."""
        await self._cliente.llamar_rpc(
            NOMBE_FUNCION_ACTUALIZAR_ROL,
            {
                "p_key": role.key,
                "p_name": role.name,
                "p_description": role.description,
                "p_permissions": list(role.permissions),
            },
        )

    async def delete(self, key: str) -> None:
        """Delete the role and its matrix."""
        await self._cliente.llamar_rpc(
            NOMBE_FUNCION_ELIMINAR_ROL,
            {"p_key": key},
        )


def _a_rol(row: dict[str, Any], matriz: list[dict[str, Any]]) -> Role:
    """Map a `roles` row and its matrix entries to a domain entity."""
    key = str(row["key"])
    return Role(
        key=key,
        name=str(row["name"]),
        description=_texto_opcional(row.get("description")),
        is_system=bool(row["is_system"]),
        permissions=tuple(
            str(permission["permission"]) for permission in matriz if str(permission["role"]) == key
        ),
    )


def _texto_opcional(value: Any) -> str | None:
    if value is None:
        return None
    texto = str(value)
    return texto or None
