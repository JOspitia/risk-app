"""Use case for retrieving the authenticated user's profile.

This is the use case for `GET /api/v1/auth/me`. It has its own rules, so it is
not a passthrough:

1. If the user has no profile, the response is `403` with code
   `profile_not_found` (SP-07 in HU-01), not 404 or 500.
2. The effective organization and role come from `organization_members`, not
   `profiles` (ADR-33).
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.application.dto.profile import ProfileDTO
from app.domain.errors import ProfileNotFoundError
from app.domain.ports.profiles import ProfileRepository


@dataclass(frozen=True)
class GetProfile:
    """Resolve the user's profile and return it as a DTO."""

    profiles: ProfileRepository

    async def execute(self, user_id: UUID) -> ProfileDTO:
        profile = await self.profiles.get(user_id)
        if profile is None:
            raise ProfileNotFoundError()

        membership = await self.profiles.current_membership(user_id)

        return ProfileDTO(
            id=profile.id,
            first_names=profile.first_names,
            last_name=profile.last_name,
            second_last_name=profile.second_last_name,
            display_name=profile.display_name,
            role=membership.role if membership else profile.role,
            organization_id=(membership.organization_id if membership else profile.organization_id),
            must_change_password=profile.must_change_password,
        )
