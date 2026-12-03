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
from app.application.dto.catalog import CatalogDTO, RoleDTO
from app.domain.ports.role_catalog import RoleCatalogRepository

# Permissions that allow reading the catalog (explicit assumption).
VIEW_CATALOG_PERMISSION = "organization.manage"
ASSIGN_ROLE_PERMISSION = "users.manage"


@dataclass(frozen=True)
class QueryCatalog:
    """Return the role catalog and the actor's effective permissions."""

    catalog: RoleCatalogRepository

    async def execute(self, ctx: AuditContext) -> CatalogDTO:
        """The catalog with the actor's effective permissions.

        The permission is checked **in the use case**, not in the router
        (CA-03), and **before** reading the catalog: if it is missing, return
        403 without querying anything.
        """
        ctx.require_any(VIEW_CATALOG_PERMISSION, ASSIGN_ROLE_PERMISSION)

        roles = await self.catalog.list()
        return CatalogDTO(
            roles=tuple(
                RoleDTO(
                    key=role.key,
                    name=role.name,
                    description=role.description,
                    is_system=role.is_system,
                    permissions=tuple(sorted(role.permissions)),
                )
                for role in roles
            ),
            effective_permissions=tuple(sorted(ctx.permissions.granted)),
        )
