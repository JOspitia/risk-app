"""Audit context: the identity making the request.

The middleware builds it before the handler, and use cases receive it. Use
cases **never see the token**; this is the safe way to carry identity.

Invalid, expired, or revoked credentials produce an **anonymous** context,
not an immediate 401: the protected-route guard raises 401 (`SKILL.md` 9).

The context also carries the actor's **effective permissions**, resolved once
per request. Permissions are checked **in the use case** (`ctx.require(...)`),
not in the router: a router that checks permissions while its use case does
not is a security hole (`SKILL.md` 9.1).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from app.domain.errors import ForbiddenError
from app.domain.services.permissions import Permissions


@dataclass(frozen=True)
class AuditContext:
    """Identity for the current request."""

    user_id: UUID | None = None
    name: str | None = None
    session_id: str | None = None
    role: str | None = None
    organization_id: UUID | None = None
    action: str | None = None
    ip: str | None = None
    user_agent: str | None = None
    permissions: Permissions = field(default_factory=Permissions.empty)

    @property
    def is_anonymous(self) -> bool:
        """Whether the request is unauthenticated."""
        return self.user_id is None

    def require(self, permission: str) -> None:
        """Check the actor's permission. Raise 403 if it is missing.

        ADR-30 fixes the order: check the permission before accessing the row.
        This check therefore runs **before** any query. A missing permission
        returns 403 without revealing whether the resource exists.

        A user without an organization cannot have organization permissions;
        the error explains this instead of merely saying that a permission is
        missing (SP-02 in HU-02).
        """
        if self.organization_id is None:
            raise ForbiddenError("The user does not belong to an organization")
        self.permissions.require(permission)

    def require_any(self, *permissions: str) -> None:
        """Like `require`, but any one of the permissions is sufficient.

        ADR-30 fixes the order: check permissions before accessing the row.
        """
        if self.organization_id is None:
            raise ForbiddenError("The user does not belong to an organization")
        self.permissions.require_any(*permissions)
