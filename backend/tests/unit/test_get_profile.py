"""Tests for the `GetProfile` use case.

This use case supports `GET /api/v1/auth/me`. Its rules are:

1. No profile -> `ProfileNotFoundError` (403), not 404 or 500.
2. The effective organization and role come from `organizaciones_miembros`
   (ADR-33), not `perfiles`.
"""

from __future__ import annotations

from uuid import UUID

import pytest

from app.application.use_cases.get_profile import GetProfile
from app.domain.entities.profile import Membership, Profile
from app.domain.errors import ProfileNotFoundError

pytestmark = pytest.mark.unit

USER_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZATION_ID = UUID("c41a0000-0000-4000-8000-000000000001")
OTHER_ORGANIZATION_ID = UUID("c41a0000-0000-4000-8000-000000000002")


class InMemoryProfileRepository:
    """In-memory implementation of the repository port."""

    def __init__(
        self,
        profile: Profile | None,
        membership: Membership | None = None,
    ) -> None:
        self.profile = profile
        self.membership = membership
        self.queries: list[str] = []

    async def get(self, user_id: UUID) -> Profile | None:
        self.queries.append("obtener")
        return self.profile

    async def membresia_actual(self, user_id: UUID) -> Membership | None:
        self.queries.append("membresia_actual")
        return self.membership


def _profile(**changes: object) -> Profile:
    base = {
        "id": USER_ID,
        "first_names": "Ana",
        "last_name": "Restrepo",
        "second_last_name": "Duque",
        "display_name": "Ana Restrepo Duque",
        "email": "ana@example.co",
        "role": "analyst",
        "organization_id": ORGANIZATION_ID,
        "must_change_password": False,
        "active": True,
    }
    base.update(changes)
    return Profile(**base)  # type: ignore[arg-type]


class TestExistingProfile:
    """The successful path."""

    async def test_returns_dto_with_user_profile_fields(self) -> None:
        caso = GetProfile(InMemoryProfileRepository(_profile()))
        result = await caso.execute(USER_ID)
        assert result.id == USER_ID
        assert result.nombres == "Ana"
        assert result.apellido_1 == "Restrepo"
        assert result.apellido_2 == "Duque"
        assert result.display_name == "Ana Restrepo Duque"
        assert result.debe_cambiar_contrasena is False

    async def test_does_not_return_the_raw_entity(self) -> None:
        """The use case returns a DTO, not the domain entity."""
        caso = GetProfile(InMemoryProfileRepository(_profile()))
        result = await caso.execute(USER_ID)
        assert not isinstance(result, Profile)
        assert not hasattr(result, "correo")
        assert not hasattr(result, "activo")


class TestMissingProfile:
    """SP-07: authenticated user without a row in `perfiles`."""

    async def test_raises_profile_not_found(self) -> None:
        caso = GetProfile(InMemoryProfileRepository(None))
        with pytest.raises(ProfileNotFoundError):
            await caso.execute(USER_ID)

    async def test_error_is_403_with_specific_code(self) -> None:
        caso = GetProfile(InMemoryProfileRepository(None))
        with pytest.raises(ProfileNotFoundError) as excepcion:
            await caso.execute(USER_ID)
        assert excepcion.value.http_status == 403
        assert excepcion.value.code == "profile_not_found"


class TestEffectiveOrganizationAndRole:
    """The effective organization and role come from membership (ADR-33)."""

    async def test_membership_overrides_profile_organization_and_role(self) -> None:
        profile = _profile(role="analyst", organization_id=ORGANIZATION_ID)
        membership = Membership(
            organization_id=OTHER_ORGANIZATION_ID,
            user_id=USER_ID,
            role="admin",
        )
        caso = GetProfile(InMemoryProfileRepository(profile, membership))
        result = await caso.execute(USER_ID)
        assert result.organization_id == OTHER_ORGANIZATION_ID
        assert result.role == "admin"

    async def test_profile_is_used_without_membership(self) -> None:
        caso = GetProfile(InMemoryProfileRepository(_profile(), None))
        result = await caso.execute(USER_ID)
        assert result.organization_id == ORGANIZATION_ID
        assert result.role == "analyst"

    async def test_organization_is_null_without_membership_or_profile_organization(self) -> None:
        caso = GetProfile(InMemoryProfileRepository(_profile(organization_id=None), None))
        result = await caso.execute(USER_ID)
        assert result.organization_id is None
