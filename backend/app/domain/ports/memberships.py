"""Output port for an organization's memberships.

Defined by the domain and implemented by the infrastructure
(`adapters/supabase`). Memberships resolve data isolation (ADR-33): a user's
effective role comes from here, not from `profiles`.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from app.domain.entities.profile import Membership


class MembershipRepository(Protocol):
    """Create and update organization memberships."""

    async def record(self, organization_id: UUID, user_id: UUID, role: str) -> None:
        """Register the user as a member of the organization with their role.

        Without this row, data isolation has nothing to resolve and the user
        cannot see anything.
        """
        ...

    async def change_role(
        self,
        organization_id: UUID,
        user_id: UUID,
        role: str,
    ) -> None:
        """Change the user's role **in that organization**.

        This is the effective role used to query the permission matrix (ADR-33).
        """
        ...

    async def find(
        self,
        organization_id: UUID,
        user_id: UUID,
    ) -> Membership | None:
        """The user's membership in the organization, or `None` if they have none.

        `None` also covers the case where RLS hides it: these cases are
        equivalent to the caller, and the use case determines the response.
        """
        ...

    async def list(self, organization_id: UUID) -> Sequence[Membership]:
        """The members of the organization, with their roles."""
        ...
