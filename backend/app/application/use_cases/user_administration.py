"""Shared components for user administration use cases.

The four use cases (create, list, update, and resend credentials) share three
rules, which live here rather than being repeated in four places:

1. **Permission** is `users.manage` and is checked in the use case before any
   query (ADR-30).
2. **The organization** is the actor's: it determines who can view and update
   each user (SP-07, CE-02).
3. **Administrator** means a role that grants `users.manage`, not a specific
   role name. The project can add roles without changing these rules (PP-04).
"""

from __future__ import annotations

from uuid import UUID

from app.application.audit.context import AuditContext
from app.domain.errors import ForbiddenError
from app.domain.ports.memberships import MembresiaRepository
from app.domain.ports.profiles import PerfilRepository
from app.domain.ports.role_catalog import CatalogoRolesRepository

# The permission required for all user administration operations.
PERMISO_GESTIONAR_USUARIOS = "users.manage"


def organizacion_del_actor(ctx: AuditContext) -> UUID:
    """The actor's effective organization.

    `ctx.require` already raises `ForbiddenError` when the actor has no
    organization. This helper lets the rest of the use case work with a `UUID`
    rather than an optional value.
    """
    if ctx.organization_id is None:
        raise ForbiddenError("The user does not belong to any organization")
    return ctx.organization_id


async def roles_de_administrador(catalogo: CatalogoRolesRepository) -> frozenset[str]:
    """Roles that grant permission to administer users.

    Resolve them from the **matrix**, not a list of names: `admin` is a system
    role, but the project allows custom roles (PP-04), and the rule must keep
    working.
    """
    roles = await catalogo.list()
    return frozenset(role.key for role in roles if PERMISO_GESTIONAR_USUARIOS in role.permissions)


async def contar_administradores_activos(
    profiles: PerfilRepository,
    memberships: MembresiaRepository,
    catalogo: CatalogoRolesRepository,
    organization_id: UUID,
) -> int:
    """Number of active administrators in the organization.

    A **deactivated** administrator does not count: the account cannot operate,
    and leaving the organization without someone able to administer it violates
    SP-09.
    """
    claves = await roles_de_administrador(catalogo)
    if not claves:
        return 0

    miembros = [
        membership
        for membership in await memberships.list(organization_id)
        if membership.role in claves
    ]
    if not miembros:
        return 0

    perfiles_de_miembros = await profiles.list([membership.user_id for membership in miembros])
    return sum(1 for profile in perfiles_de_miembros if profile.active)
