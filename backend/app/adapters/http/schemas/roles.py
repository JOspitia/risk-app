"""API resources and requests for the role catalog.

Resources define the security boundary: only fields explicitly listed here
leave the application. Requests reject unknown fields so clients cannot
silently send unsupported values or supply an effective role (CA-06).
"""

from __future__ import annotations

from typing import Annotated

from pydantic import ConfigDict, Field

from app.adapters.http.schemas.base import ApiModel
from app.application.dto.catalog import CatalogDTO, PermissionsDTO, RoleDTO

# Role and permission keys use lowercase dot-separated segments.
ROLE_KEY_PATTERN = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$"

RoleKey = Annotated[str, Field(pattern=ROLE_KEY_PATTERN, description="Role or permission key")]


class RoleResource(ApiModel):
    """A catalog role and its granted permissions."""

    key: str
    name: str
    description: str | None = None
    is_system: bool = Field(description="Whether this built-in role is protected from changes")
    permissions: list[str]

    @classmethod
    def from_model(cls, role: RoleDTO) -> RoleResource:
        return cls(
            key=role.key,
            name=role.name,
            description=role.description,
            is_system=role.is_system,
            permissions=list(role.permissions),
        )


class RoleCatalogResource(ApiModel):
    """The role catalog and the authenticated user's effective permissions."""

    roles: list[RoleResource]
    effective_permissions: list[str]

    @classmethod
    def from_model(cls, catalog: CatalogDTO) -> RoleCatalogResource:
        return cls(
            roles=[RoleResource.from_model(role) for role in catalog.roles],
            effective_permissions=list(catalog.effective_permissions),
        )


class PermissionsResource(ApiModel):
    """Effective permissions for the authenticated user."""

    permissions: list[str]

    @classmethod
    def from_model(cls, permissions: PermissionsDTO) -> PermissionsResource:
        return cls(permissions=list(permissions.permissions))


class CreateRoleRequest(ApiModel):
    """Create a role in the catalog."""

    key: RoleKey
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    permissions: list[RoleKey] = Field(
        default_factory=list,
        description="Permissions granted to the role; each key must exist in the catalog.",
    )

    model_config = ConfigDict(extra="forbid")


class UpdateRoleRequest(ApiModel):
    """Update a role; a supplied permissions list replaces the entire matrix."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    permissions: list[RoleKey] | None = None

    model_config = ConfigDict(extra="forbid")
