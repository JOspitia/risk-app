"""Use case for updating an organization user.

This is the use case for `PATCH /api/v1/users/{user_id}`. Fields omitted
from the request remain unchanged: the request can update the role,
organization, or status, and each change is optional.

There are four rules, all of them business rules:

1. **Check the permission first** (ADR-30): without `users.manage`, return 403
   without querying the row (CA-06, SP-01).
2. **The user must belong to the actor's organization.** If the user is not
   found but the account exists, it belongs to another organization: return
   403 (SP-11, CA-09). If the account does not exist either, return 404.
3. **A deactivated user cannot be edited**: reactivate the user before
   changing their role (SP-12).
4. **An administrator cannot remove their own permissions** (SP-10), and **the
   organization cannot be left without an active administrator** (SP-09).

**The effective role comes from membership** (ADR-33), so the change is written
there first: permissions are resolved on every request, without caching, so
the change takes effect on the next request (CA-12).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import NoReturn
from uuid import UUID

from app.application.audit.context import AuditContext
from app.application.dto.user import UpdateUserCommand, UserDTO, user_to_dto
from app.application.use_cases.user_administration import (
    MANAGE_USERS_PERMISSION,
    actor_organization,
    administrator_roles,
    count_active_administrators,
)
from app.domain.entities.audit import AuditEvent
from app.domain.entities.profile import Membership
from app.domain.errors import (
    DeactivatedUserError,
    ForbiddenError,
    LastAdministratorError,
    NotFoundError,
    OwnRoleChangeError,
    UnknownRoleError,
)
from app.domain.ports.audit import AuditRepository
from app.domain.ports.memberships import MembershipRepository
from app.domain.ports.profiles import ProfileRepository
from app.domain.ports.role_catalog import RoleCatalogRepository
from app.domain.ports.user_administration import UserAdministrator

ROLE_UPDATED_ACTION = "user.role_updated"
USER_DEACTIVATED_ACTION = "user.deactivated"
USER_REACTIVATED_ACTION = "user.reactivated"


@dataclass(frozen=True)
class UpdateUser:
    """Change a member's role, organization, or status."""

    profiles: ProfileRepository
    memberships: MembershipRepository
    catalog: RoleCatalogRepository
    administrator: UserAdministrator
    audit: AuditRepository

    async def execute(
        self,
        cmd: UpdateUserCommand,
        ctx: AuditContext,
    ) -> UserDTO:
        """The updated user.

        403 if permission is missing or the user belongs to another
        organization; 404 if the user does not exist; 422 if the role does not
        exist, the user is deactivated, or the operation would leave the
        organization without an administrator.
        """
        ctx.require(MANAGE_USERS_PERMISSION)
        organization_id = actor_organization(ctx)

        # 1. The user must belong to the actor's organization.
        membership = await self.memberships.find(organization_id, cmd.user_id)
        if membership is None:
            await self._respond_for_invisible_user(cmd.user_id)
        profile = await self.profiles.get(cmd.user_id)
        if profile is None:
            raise NotFoundError("The user does not exist in this organization")

        # 2. The actor determines the organization, not the request body.
        if cmd.organization_id is not None and cmd.organization_id != organization_id:
            raise ForbiddenError(
                "Only users in the administrator's organization can be modified",
            )

        # 3. The role must exist in the matrix (SP-06).
        new_role = None
        if cmd.role is not None:
            new_role = await self.catalog.get(cmd.role)
            if new_role is None:
                raise UnknownRoleError(role_key=cmd.role)

        # 4. A deactivated user cannot be edited without reactivating them (SP-12).
        if not profile.active and cmd.role is not None and cmd.active is not True:
            raise DeactivatedUserError()

        # 5. An administrator cannot remove their own permissions (SP-10).
        if new_role is not None and cmd.user_id == ctx.user_id:
            await self._verify_own_role(membership.role, new_role.permissions)

        # 6. The organization cannot be left without an active administrator.
        if cmd.active is False and profile.active:
            await self._verify_remaining_administrators(organization_id, membership)

        # 7. Apply the writes. Update the effective role in membership first,
        #    because the permission resolver reads it there (ADR-33).
        if cmd.role is not None:
            await self.memberships.change_role(organization_id, cmd.user_id, cmd.role)
            await self.profiles.change_role(cmd.user_id, cmd.role)
            await self._record(ROLE_UPDATED_ACTION, cmd, ctx, {"role": cmd.role})

        if cmd.active is not None:
            await self.profiles.change_status(cmd.user_id, cmd.active)
            if cmd.active:
                await self.administrator.reactivate_account(cmd.user_id)
                await self._record(
                    USER_REACTIVATED_ACTION,
                    cmd,
                    ctx,
                    {"active": True},
                )
            else:
                await self.administrator.deactivate_account(cmd.user_id)
                await self._record(
                    USER_DEACTIVATED_ACTION,
                    cmd,
                    ctx,
                    {"active": False},
                )

        effective_role = cmd.role if cmd.role is not None else membership.role
        effective_active = cmd.active if cmd.active is not None else profile.active
        return user_to_dto(
            replace(profile, role=effective_role, active=effective_active),
            replace(membership, role=effective_role),
        )

    async def _respond_for_invisible_user(self, user_id: UUID) -> NoReturn:
        """Distinguish "does not exist" from "belongs to another organization" (SP-11).

        RLS hides users from other organizations, so the actor's JWT alone
        cannot establish whether the user exists. The identity provider can
        confirm that the account exists but does not belong to this
        organization.
        """
        if await self.administrator.account_exists(user_id):
            raise ForbiddenError("The user belongs to another organization")
        raise NotFoundError("The user does not exist in this organization")

    async def _verify_own_role(
        self,
        current_role: str,
        new_permissions: tuple[str, ...],
    ) -> None:
        """An administrator cannot assign themselves a role with fewer permissions.

        The new role must include **all** permissions of the current role;
        otherwise, it grants fewer permissions (SP-10).
        """
        current = await self.catalog.get(current_role)
        if current is None:
            return
        if not set(new_permissions).issuperset(current.permissions):
            raise OwnRoleChangeError()

    async def _verify_remaining_administrators(
        self,
        organization_id: UUID,
        membership: Membership,
    ) -> None:
        """The organization cannot be left without an active administrator.

        A deactivated administrator cannot administer anything, so they do not
        count (SP-09).
        """
        roles_admin = await administrator_roles(self.catalog)
        if membership.role not in roles_admin:
            return
        active_members = await count_active_administrators(
            self.profiles,
            self.memberships,
            self.catalog,
            organization_id,
        )
        if active_members <= 1:
            raise LastAdministratorError()

    async def _record(
        self,
        action: str,
        cmd: UpdateUserCommand,
        ctx: AuditContext,
        details: dict[str, object],
    ) -> None:
        """Record the change in the audit log with the actor and affected user."""
        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action=ctx.action or action,
                entity="user",
                user_id=ctx.user_id,
                entity_id=cmd.user_id,
                organization_id=ctx.organization_id,
                details=details,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
