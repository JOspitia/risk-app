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
from app.domain.ports.memberships import MembershipRepository
from app.domain.ports.profiles import ProfileRepository
from app.domain.ports.role_catalog import RoleCatalogRepository

# The permission required for all user administration operations.
MANAGE_USERS_PERMISSION = "users.manage"


def actor_organization(ctx: AuditContext) -> UUID:
    """The actor's effective organization.

    `ctx.require` already raises `ForbiddenError` when the actor has no
    organization. This helper lets the rest of the use case work with a `UUID`
    rather than an optional value.
    """
    if ctx.organization_id is None:
        raise ForbiddenError("The user does not belong to any organization")
    return ctx.organization_id


async def administrator_roles(catalog: RoleCatalogRepository) -> frozenset[str]:
    """Roles that grant permission to administer users.

    Resolve them from the **matrix**, not a list of names: `admin` is a system
    role, but the project allows custom roles (PP-04), and the rule must keep
    working.
    """
    roles = await catalog.list()
    return frozenset(role.key for role in roles if MANAGE_USERS_PERMISSION in role.permissions)


async def count_active_administrators(
    profiles: ProfileRepository,
    memberships: MembershipRepository,
    catalog: RoleCatalogRepository,
    organization_id: UUID,
) -> int:
    """Number of active administrators in the organization.

    A **deactivated** administrator does not count: the account cannot operate,
    and leaving the organization without someone able to administer it violates
    SP-09.
    """
    keys = await administrator_roles(catalog)
    if not keys:
        return 0

    members = [
        membership
        for membership in await memberships.list(organization_id)
        if membership.role in keys
    ]
    if not members:
        return 0

    member_profiles = await profiles.list([membership.user_id for membership in members])
    return sum(1 for profile in member_profiles if profile.active)
