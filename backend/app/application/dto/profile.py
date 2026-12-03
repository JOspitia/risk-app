"""Profile output DTO.

The use case returns **DTOs**, not raw entities: the API boundary determines
which fields are exposed, and adding a column to the entity cannot change that
by accident.

DTOs are not Pydantic models; they are plain data. The input adapter converts
them into a `Resource`, which is an API model.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.domain.entities.profile import Membership, Profile


@dataclass(frozen=True)
class ProfileDTO:
    """What the use case knows about the authenticated user's profile.

    `organizacion_id` is the **effective** organization: the current
    membership in `organizaciones_miembros`, which determines isolation
    (ADR-33). If the user has no membership, `perfiles.organizacion_id` is
    used as a fallback so this field never identifies another user's
    organization.
    """

    id: UUID
    first_names: str
    last_name: str
    second_last_name: str | None
    display_name: str | None
    role: str
    organization_id: UUID | None
    debe_cambiar_contrasena: bool


def profile_to_dto(profile: Profile, membership: Membership | None) -> ProfileDTO:
    """Map the domain entity to the output DTO.

    The effective organization and role come from the **membership** (ADR-33),
    not `perfiles`. The profile is the fallback when no membership exists.

    This mapping lives here rather than in a use case because two use cases
    need it: one for the actor and one for an organization member.
    """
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
