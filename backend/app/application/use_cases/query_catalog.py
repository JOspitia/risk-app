"""Use case for querying the role and permission catalog.

This is the use case for `GET /api/v1/roles`. It returns **two** things:

1. The catalog: roles and the permissions granted to each. The administration
   screen displays this information.
2. The authenticated user's **effective permissions**: what the user can do
   now. These do not come from the request or a header; they come from
   `organizations_members` (CA-06).

**Explicit assumption.** **Two** different roles can use this case, so either
permission is sufficient:

- `organization.manage`, which HU-02 (section 7.3) grants to the
  administration screen to view the matrix.
- `users.manage`, which requires **reading** the catalog to **assign** a role
  when creating or updating a user. Without it, user administrators cannot
  assign a role that has no members yet.

Requiring `users.manage` to write the catalog (see `manage_roles.py`) while
allowing either permission to read it remains a deliberate decision, not an
oversight; it is recorded in `docs/PENDING-DECISIONS.md`.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.audit.context import AuditContext
from app.application.dto.catalog import CatalogoDTO, RolDTO
from app.domain.ports.role_catalog import CatalogoRolesRepository

# Permissions that allow reading the catalog (explicit assumption).
PERMISO_VER_CATALOGO = "organization.manage"
PERMISO_ASIGNAR_ROL = "users.manage"


@dataclass(frozen=True)
class ConsultarCatalogo:
    """Return the role catalog and the actor's effective permissions."""

    catalogo: CatalogoRolesRepository

    async def execute(self, ctx: AuditContext) -> CatalogoDTO:
        """The catalog with the actor's effective permissions.

        The permission is checked **in the use case**, not in the router
        (CA-03), and **before** reading the catalog: if it is missing, return
        403 without querying anything.
        """
        ctx.require_any(PERMISO_VER_CATALOGO, PERMISO_ASIGNAR_ROL)

        roles = await self.catalogo.list()
        return CatalogoDTO(
            roles=tuple(
                RolDTO(
                    key=role.key,
                    name=role.name,
                    description=role.description,
                    is_system=role.is_system,
                    permissions=tuple(sorted(role.permissions)),
                )
                for role in roles
            ),
            permisos_efectivos=tuple(sorted(ctx.permissions.granted)),
        )
