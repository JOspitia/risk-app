"""DTOs for an organization user.

The use case returns **DTOs**, not raw entities: the API boundary decides
which fields are exposed, and adding a column to the entity cannot change that
by accident (`SKILL.md` 1.8).

The difference from `ProfileDTO` is `activo`: account status is part of user
administration (accounts can be deactivated and reactivated), not the profile
that users see about themselves.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.domain.entities.profile import Membership, Profile


@dataclass(frozen=True)
class CrearUsuarioCommand:
    """Request data for creating an organization user.

    `organizacion_id` is included because the form sends a preselected value,
    but the use case checks it against the actor's organization: the requester,
    not the body, determines the organization (CE-02).
    """

    first_names: str
    last_name: str
    second_last_name: str | None
    email: str
    role: str
    organization_id: UUID


@dataclass(frozen=True)
class ModificarUsuarioCommand:
    """Changes to a user's role, organization, or status.

    Omitted values remain unchanged: every field is optional, and only
    requested changes are written.
    """

    user_id: UUID
    role: str | None = None
    organization_id: UUID | None = None
    active: bool | None = None


@dataclass(frozen=True)
class ReenviarCredencialCommand:
    """Request data for resending an existing user's temporary credential."""

    user_id: UUID


@dataclass(frozen=True)
class UsuarioDTO:
    """An organization user with their role and status."""

    id: UUID
    first_names: str
    last_name: str
    second_last_name: str | None
    display_name: str | None
    email: str
    role: str
    organization_id: UUID | None
    debe_cambiar_contrasena: bool
    active: bool


def usuario_a_dto(profile: Profile, membership: Membership | None) -> UsuarioDTO:
    """Map the domain entity to the output DTO.

    The effective role and organization come from the **membership** (ADR-33),
    not `perfiles`: the profile stores a copy, while membership is the source
    of truth for isolation.
    """
    return UsuarioDTO(
        id=profile.id,
        first_names=profile.first_names,
        last_name=profile.last_name,
        second_last_name=profile.second_last_name,
        display_name=profile.display_name,
        email=profile.email,
        role=membership.role if membership else profile.role,
        organization_id=(membership.organization_id if membership else profile.organization_id),
        debe_cambiar_contrasena=profile.must_change_password,
        active=profile.active,
    )
