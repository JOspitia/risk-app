"""Use case for retrieving the authenticated user's profile.

This is the use case for `GET /api/v1/auth/me`. It has its own rules, so it is
not a passthrough:

1. If the user has no profile, the response is `403` with code
   `perfil_inexistente` (SP-07 in HU-01), not 404 or 500.
2. The effective organization and role come from `organizaciones_miembros`, not
   `perfiles` (ADR-33).
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.application.dto.profile import ProfileDTO
from app.domain.errors import ProfileNotFoundError
from app.domain.ports.profiles import PerfilRepository


@dataclass(frozen=True)
class GetProfile:
    """Resolve the user's profile and return it as a DTO."""

    profiles: PerfilRepository

    async def execute(self, user_id: UUID) -> ProfileDTO:
        profile = await self.profiles.get(user_id)
        if profile is None:
            raise ProfileNotFoundError()

        membership = await self.profiles.membresia_actual(user_id)

        return ProfileDTO(
            id=profile.id,
            first_names=profile.first_names,
            last_name=profile.last_name,
            second_last_name=profile.second_last_name,
            display_name=profile.display_name,
            role=membership.role if membership else profile.role,
            organization_id=(membership.organization_id if membership else profile.organization_id),
            debe_cambiar_contrasena=profile.must_change_password,
        )
