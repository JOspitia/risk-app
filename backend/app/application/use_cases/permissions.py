"""Use cases for resolving and retrieving the authenticated user's permissions.

Resolve permissions **once per request** and store them in the audit context.
This use case makes no authorization decisions; it queries the repository and
returns the set.

Three cases return an **empty** set and all result in the same response (403):

- The user is deactivated: deactivation takes precedence over permissions
  (HU-02 assumption 4).
- The user does not belong to any organization.
- The role in `organizaciones_miembros` is missing from the catalog (SP-04).

**The role always comes from `organizaciones_miembros`**, never from the
request body or a header (CA-06).
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.audit.context import AuditContext
from app.application.dto.catalog import PermissionsDTO
from app.domain.errors import ForbiddenError
from app.domain.ports.permissions import PermissionsRepository
from app.domain.services.permissions import Permissions


@dataclass(frozen=True)
class ResolvePermissions:
    """Resolve the actor's effective permission set."""

    permissions: PermissionsRepository

    async def execute(self, ctx: AuditContext) -> Permissions:
        """Return the effective permissions or an empty set.

        Without an organization, there are no organization permissions. Return
        an empty set; the use case that requires a permission performs the
        check that raises 403.
        """
        if ctx.organization_id is None:
            return Permissions.empty()

        return Permissions(await self.permissions.effective_permissions())


@dataclass(frozen=True)
class GetPermissions:
    """Return the authenticated user's effective permissions to the UI.

    They come from the context, where they were resolved **once per request**.
    The request does not supply permissions; the backend resolves them (CA-06).
    """

    async def execute(self, ctx: AuditContext) -> PermissionsDTO:
        """Return the actor's permission set.

        Without an organization, there are no organization permissions; return
        403 with the reason (SP-02). A deactivated user never reaches this
        method: they have no profile, and the guard rejects them first (SP-03).
        """
        if ctx.organization_id is None:
            raise ForbiddenError("The user does not belong to any organization")
        return PermissionsDTO(permissions=tuple(sorted(ctx.permissions.granted)))
