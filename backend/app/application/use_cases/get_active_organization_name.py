"""Look up the display name for the session's already resolved organization."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.application.dto.profile import ProfileDTO


class OrganizationNameReader(Protocol):
    async def get_name(self, organization_id: UUID) -> str | None: ...


@dataclass(frozen=True)
class GetActiveOrganizationName:
    organizations: OrganizationNameReader

    async def execute(self, profile: ProfileDTO) -> str | None:
        if profile.organization_id is None:
            return None
        return await self.organizations.get_name(profile.organization_id)
