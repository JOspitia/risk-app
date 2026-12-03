"""API resources and requests for user administration.

Resources define which fields leave the application. Temporary credentials
are never included in a response (HU-03 CA-02, CE-08). Request models reject
unknown fields so clients cannot set system-controlled values such as account
status or the required-password-change flag.
"""

from __future__ import annotations

import re
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator

from app.adapters.http.schemas.base import ApiModel
from app.application.dto.user import UsuarioDTO

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
MAX_TEXT_LENGTH = 120


class UserResource(ApiModel):
    """User fields visible to organization administrators."""

    id: UUID = Field(description="User identifier")
    first_name: str
    last_name: str
    second_last_name: str | None = None
    display_name: str | None = None
    email: str
    role: str = Field(description="The user's effective organization role")
    organization_id: UUID | None = Field(
        default=None,
        description="The user's effective organization, or null if they belong to none.",
    )
    must_change_password: bool = False
    active: bool = Field(default=True, description="Whether the account is active")

    @classmethod
    def from_model(cls, user: UsuarioDTO) -> UserResource:
        return cls(
            id=user.id,
            first_name=user.first_names,
            last_name=user.last_name,
            second_last_name=user.second_last_name,
            display_name=user.display_name,
            email=user.email,
            role=user.role,
            organization_id=user.organization_id,
            must_change_password=user.debe_cambiar_contrasena,
            active=user.active,
        )


class CreateUserRequest(ApiModel):
    """Create a user in the administrator's organization."""

    first_name: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    last_name: str = Field(min_length=1, max_length=MAX_TEXT_LENGTH)
    second_last_name: str | None = Field(default=None, max_length=MAX_TEXT_LENGTH)
    email: str = Field(max_length=254)
    role: str = Field(min_length=1, max_length=60)
    organization_id: UUID = Field(
        description="The user's organization; it must match the administrator's organization.",
    )

    model_config = ConfigDict(extra="forbid")

    @field_validator("first_name", "last_name", "second_last_name", mode="before")
    @classmethod
    def _trim_names(cls, value: object) -> object:
        """Trim leading and trailing whitespace from names."""
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, value: object) -> object:
        """Normalize the email address and reject invalid formats.

        `Ana@X.com` and `ana@x.com` identify the same person (EC-01). Whitespace
        is trimmed (EC-02), and malformed addresses return 422 (SP-05).
        """
        if not isinstance(value, str):
            return value
        email = value.strip().lower()
        if not re.match(EMAIL_PATTERN, email):
            raise ValueError("The email is not valid")
        return email


class UpdateUserRequest(ApiModel):
    """Update a user's role, organization, or active status."""

    role: str | None = Field(default=None, min_length=1, max_length=60)
    organization_id: UUID | None = None
    active: bool | None = None

    model_config = ConfigDict(extra="forbid")
