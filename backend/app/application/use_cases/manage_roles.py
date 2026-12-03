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
`usuarios.gestionar` permission, which is already available in the matrix. If
the client disagrees, record it in `docs/PENDING-DECISIONS.md`.

Reading the catalog requires a different permission,
`organizacion.gestionar`; see `query_catalog.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.application.audit.context import AuditContext
from app.application.dto.catalog import ActualizarRolCommand, CrearRolCommand, RolDTO
from app.domain.entities.audit import AuditEvent
from app.domain.entities.role import Role
from app.domain.errors import NotFoundError, SystemRoleError
from app.domain.ports.audit import AuditRepository
from app.domain.ports.role_catalog import CatalogoRolesRepository

# The permission required to write to the catalog (explicit assumption).
PERMISO_GESTIONAR_ROLES = "users.manage"

ACCION_CREAR_ROL = "role.created"
ACCION_MODIFICAR_ROL = "role.updated"
ACCION_ELIMINAR_ROL = "role.deleted"


async def _registrar(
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
            entity="rol",
            user_id=ctx.user_id,
            organization_id=ctx.organization_id,
            details={"clave": key, "permisos": list(permissions)},
            ip=ctx.ip,
            user_agent=ctx.user_agent,
        ),
    )


@dataclass(frozen=True)
class CrearRol:
    """Create a catalog role and add it to the matrix."""

    catalogo: CatalogoRolesRepository
    audit: AuditRepository

    async def execute(self, cmd: CrearRolCommand, ctx: AuditContext) -> RolDTO:
        """Create the role.

        If the key already exists, the database responds with 409 (SP-07).
        Newly created roles are never system roles; those ship with the system.
        """
        ctx.require(PERMISO_GESTIONAR_ROLES)

        role = Role(
            key=cmd.key,
            name=cmd.name,
            description=cmd.description,
            is_system=False,
            permissions=tuple(sorted(cmd.permissions)),
        )
        await self.catalogo.create(role)
        await _registrar(self.audit, ACCION_CREAR_ROL, role.key, role.permissions, ctx)

        return _a_dto(role)


@dataclass(frozen=True)
class ActualizarRol:
    """Update a catalog role's name or permission matrix."""

    catalogo: CatalogoRolesRepository
    audit: AuditRepository

    async def execute(self, cmd: ActualizarRolCommand, ctx: AuditContext) -> RolDTO:
        """Update the role.

        A missing role results in 404: permission was granted, but the row was
        not found. A system role results in 422 (SP-05).
        """
        ctx.require(PERMISO_GESTIONAR_ROLES)

        current = await self.catalogo.get(cmd.key)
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
        await self.catalogo.update(role)
        await _registrar(self.audit, ACCION_MODIFICAR_ROL, role.key, role.permissions, ctx)

        return _a_dto(role)


@dataclass(frozen=True)
class EliminarRol:
    """Delete a catalog role."""

    catalogo: CatalogoRolesRepository
    audit: AuditRepository

    async def execute(self, key: str, ctx: AuditContext) -> RolDTO:
        """Delete the role.

        A missing role results in 404. A system role results in 422 (SP-06).
        """
        ctx.require(PERMISO_GESTIONAR_ROLES)

        current = await self.catalogo.get(key)
        if current is None:
            raise NotFoundError(f"Role '{key}' does not exist")
        if current.is_system:
            raise SystemRoleError(role_key=key)

        await self.catalogo.delete(key)
        await _registrar(
            self.audit,
            ACCION_ELIMINAR_ROL,
            current.key,
            current.permissions,
            ctx,
        )
        return _a_dto(current)


def _a_dto(role: Role) -> RolDTO:
    """Convert the domain entity to the output DTO."""
    return RolDTO(
        key=role.key,
        name=role.name,
        description=role.description,
        is_system=role.is_system,
        permissions=tuple(sorted(role.permissions)),
    )
