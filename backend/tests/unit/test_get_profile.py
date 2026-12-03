"""Tests for the `GetProfile` use case.

This use case supports `GET /api/v1/auth/me`. Its rules are:

1. No profile -> `ProfileNotFoundError` (403), not 404 or 500.
2. The effective organization and role come from `organization_members`
   (ADR-33), not `profiles`.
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
        self.queries.append("get")
        return self.profile

    async def current_membership(self, user_id: UUID) -> Membership | None:
        self.queries.append("current_membership")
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
        use_case = GetProfile(InMemoryProfileRepository(_profile()))
        result = await use_case.execute(USER_ID)
        assert result.id == USER_ID
        assert result.first_names == "Ana"
        assert result.last_name == "Restrepo"
        assert result.second_last_name == "Duque"
        assert result.display_name == "Ana Restrepo Duque"
        assert result.must_change_password is False

    async def test_does_not_return_the_raw_entity(self) -> None:
        """The use case returns a DTO, not the domain entity."""
        use_case = GetProfile(InMemoryProfileRepository(_profile()))
        result = await use_case.execute(USER_ID)
        assert not isinstance(result, Profile)
        assert not hasattr(result, "email")
        assert not hasattr(result, "active")


class TestMissingProfile:
    """SP-07: authenticated user without a row in `profiles`."""

    async def test_raises_profile_not_found(self) -> None:
        use_case = GetProfile(InMemoryProfileRepository(None))
        with pytest.raises(ProfileNotFoundError):
            await use_case.execute(USER_ID)

    async def test_error_is_403_with_specific_code(self) -> None:
        use_case = GetProfile(InMemoryProfileRepository(None))
        with pytest.raises(ProfileNotFoundError) as exception:
            await use_case.execute(USER_ID)
        assert exception.value.http_status == 403
        assert exception.value.code == "profile_not_found"


class TestEffectiveOrganizationAndRole:
    """The effective organization and role come from membership (ADR-33)."""

    async def test_membership_overrides_profile_organization_and_role(self) -> None:
        profile = _profile(role="analyst", organization_id=ORGANIZATION_ID)
        membership = Membership(
            organization_id=OTHER_ORGANIZATION_ID,
            user_id=USER_ID,
            role="admin",
        )
        use_case = GetProfile(InMemoryProfileRepository(profile, membership))
        result = await use_case.execute(USER_ID)
        assert result.organization_id == OTHER_ORGANIZATION_ID
        assert result.role == "admin"

    async def test_profile_is_used_without_membership(self) -> None:
        use_case = GetProfile(InMemoryProfileRepository(_profile(), None))
        result = await use_case.execute(USER_ID)
        assert result.organization_id == ORGANIZATION_ID
        assert result.role == "analyst"

    async def test_organization_is_null_without_membership_or_profile_organization(self) -> None:
        use_case = GetProfile(InMemoryProfileRepository(_profile(organization_id=None), None))
        result = await use_case.execute(USER_ID)
        assert result.organization_id is None
