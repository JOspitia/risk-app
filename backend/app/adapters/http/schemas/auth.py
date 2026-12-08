"""Authentication API resources.

The resource is **the security boundary**: it decides which fields are
returned. Adding a column to an entity does not add a resource field, so
`password_hash`, refresh tokens, and other internal columns cannot appear in a
response unless explicitly added here (CA-07).
"""

from __future__ import annotations

from typing import Self
from uuid import UUID

from pydantic import Field

from app.adapters.http.schemas.base import ApiModel
from app.application.dto.profile import ProfileDTO
from app.application.dto.session import PasswordChangeConfirmationDTO, SessionSignOutDTO


class ProfileResource(ApiModel):
    """Profile fields visible to the client.

    Do not expose `auth.users`, password hashes, refresh tokens, or the service
    key. Include only the fields specified by HU-01.
    """

    id: UUID = Field(description="User identifier")
    first_name: str
    last_name: str
    second_last_name: str | None = None
    display_name: str | None = None
    role: str = Field(description="The user's effective role")
    organization_id: UUID | None = Field(
        default=None,
        description="The user's effective organization, or null if they belong to none.",
    )
    must_change_password: bool = False

    @classmethod
    def from_model(cls, profile: ProfileDTO) -> Self:
        return cls(
            id=profile.id,
            first_name=profile.first_names,
            last_name=profile.last_name,
            second_last_name=profile.second_last_name,
            display_name=profile.display_name,
            role=profile.role,
            organization_id=profile.organization_id,
            must_change_password=profile.must_change_password,
        )


class SessionProfileResource(ProfileResource):
    """Session-only profile fields; the user administration response is unchanged."""

    organization_name: str | None = Field(
        default=None,
        description="The effective organization's name when visible to the user.",
    )

    @classmethod
    def from_profile(cls, profile: ProfileDTO, name: str | None) -> SessionProfileResource:
        result = cls.from_model(profile)
        return result.model_copy(update={"organization_name": name})


class SessionSignOutResource(ApiModel):
    """Sign-out confirmation."""

    session_id: str = Field(description="Revoked session")
    revoked: bool

    @classmethod
    def from_model(cls, result: SessionSignOutDTO) -> SessionSignOutResource:
        return cls(session_id=result.session_id, revoked=result.revoked)


class PasswordChangeConfirmationResource(ApiModel):
    """Password-change confirmation.

    The password is **never sent**: Supabase Auth owns the credential, and the
    backend neither sees nor verifies it. This resource confirms that the
    `must_change_password` flag was cleared.
    """

    user_id: UUID = Field(description="User whose password change was confirmed")
    confirmed: bool

    @classmethod
    def from_model(
        cls, result: PasswordChangeConfirmationDTO
    ) -> PasswordChangeConfirmationResource:
        return cls(user_id=result.user_id, confirmed=result.confirmed)
