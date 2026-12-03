"""Use cases for managing the role catalog.

Three operations: **create**, **update**, and **delete** a role. All three
follow the same rules:

1. **The permission is checked in the use case**, not in the router (CA-03),
   and it is checked **before** querying the row (ADR-30): if it is missing,
   the response is 403 and no query is made.
2. **System roles cannot be changed** (CA-09, SP-05, SP-06): a role with
   `is_system = true` cannot be updated or deleted. System roles are changed
   through a migration, not a click.
3. **The role and its permission matrix are written together or not at all**:
   the write is one atomic database operation, not three requests.

**Explicit assumption.** All three operations require the
`users.manage` permission, which is already available in the matrix. If
the client disagrees, record it in `docs/PENDING-DECISIONS.md`.

Reading the catalog requires a different permission,
`organization.manage`; see `query_catalog.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.application.audit.context import AuditContext
from app.application.dto.catalog import CreateRoleCommand, RoleDTO, UpdateRoleCommand
from app.domain.entities.audit import AuditEvent
from app.domain.entities.role import Role
from app.domain.errors import NotFoundError, SystemRoleError
from app.domain.ports.audit import AuditRepository
from app.domain.ports.role_catalog import RoleCatalogRepository

# The permission required to write to the catalog (explicit assumption).
MANAGE_ROLES_PERMISSION = "users.manage"

CREATE_ROLE_ACTION = "role.created"
UPDATE_ROLE_ACTION = "role.updated"
DELETE_ROLE_ACTION = "role.deleted"


async def _record(
    audit: AuditRepository,
    action: str,
    key: str,
    permissions: Sequence[str],
    ctx: AuditContext,
) -> None:
    """Record the catalog change in the audit log.

    Changing the matrix changes what everyone can do, so the change and its
    actor are recorded.
    """
    await audit.record(
        AuditEvent(
            actor=ctx.name or str(ctx.user_id),
            action=ctx.action or action,
            entity="role",
            user_id=ctx.user_id,
            organization_id=ctx.organization_id,
            details={"key": key, "permissions": list(permissions)},
            ip=ctx.ip,
            user_agent=ctx.user_agent,
        ),
    )


@dataclass(frozen=True)
class CreateRole:
    """Create a catalog role and add it to the matrix."""

    catalog: RoleCatalogRepository
    audit: AuditRepository

    async def execute(self, cmd: CreateRoleCommand, ctx: AuditContext) -> RoleDTO:
        """Create the role.

        If the key already exists, the database responds with 409 (SP-07).
        Newly created roles are never system roles; those ship with the system.
        """
        ctx.require(MANAGE_ROLES_PERMISSION)

        role = Role(
            key=cmd.key,
            name=cmd.name,
            description=cmd.description,
            is_system=False,
            permissions=tuple(sorted(cmd.permissions)),
        )
        await self.catalog.create(role)
        await _record(self.audit, CREATE_ROLE_ACTION, role.key, role.permissions, ctx)

        return _to_dto(role)


@dataclass(frozen=True)
class UpdateRole:
    """Update a catalog role's name or permission matrix."""

    catalog: RoleCatalogRepository
    audit: AuditRepository

    async def execute(self, cmd: UpdateRoleCommand, ctx: AuditContext) -> RoleDTO:
        """Update the role.

        A missing role results in 404: permission was granted, but the row was
        not found. A system role results in 422 (SP-05).
        """
        ctx.require(MANAGE_ROLES_PERMISSION)

        current = await self.catalog.get(cmd.key)
        if current is None:
            raise NotFoundError(f"Role '{cmd.key}' does not exist")
        if current.is_system:
            raise SystemRoleError(role_key=cmd.key)

        role = Role(
            key=current.key,
            name=cmd.name if cmd.name is not None else current.name,
            description=cmd.description if cmd.description is not None else current.description,
            is_system=current.is_system,
            permissions=(
                tuple(sorted(cmd.permissions))
                if cmd.permissions is not None
                else tuple(sorted(current.permissions))
            ),
        )
        await self.catalog.update(role)
        await _record(self.audit, UPDATE_ROLE_ACTION, role.key, role.permissions, ctx)

        return _to_dto(role)


@dataclass(frozen=True)
class DeleteRole:
    """Delete a catalog role."""

    catalog: RoleCatalogRepository
    audit: AuditRepository

    async def execute(self, key: str, ctx: AuditContext) -> RoleDTO:
        """Delete the role.

        A missing role results in 404. A system role results in 422 (SP-06).
        """
        ctx.require(MANAGE_ROLES_PERMISSION)

        current = await self.catalog.get(key)
        if current is None:
            raise NotFoundError(f"Role '{key}' does not exist")
        if current.is_system:
            raise SystemRoleError(role_key=key)

        await self.catalog.delete(key)
        await _record(
            self.audit,
            DELETE_ROLE_ACTION,
            current.key,
            current.permissions,
            ctx,
        )
        return _to_dto(current)


def _to_dto(role: Role) -> RoleDTO:
    """Convert the domain entity to the output DTO."""
    return RoleDTO(
        key=role.key,
        name=role.name,
        description=role.description,
        is_system=role.is_system,
        permissions=tuple(sorted(role.permissions)),
    )
