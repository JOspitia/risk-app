"""HTTP resources for service health.

The resource is the **security boundary**: it determines which fields are
exposed. The readiness probe returns **system catalog** counts (loaded roles
and permissions), not personal data such as emails, assigned roles, or
documents.
"""

from __future__ import annotations

from pydantic import Field

from app.adapters.http.schemas.base import ApiModel
from app.application.dto.health import AvailabilityDTO


class AvailabilityResource(ApiModel):
    """Service availability data exposed to the client."""

    status: str = Field(description="`ok` when the service can receive traffic")
    roles_loaded: int = Field(description="Number of roles loaded in the schema")
    permissions_loaded: int = Field(description="Number of permissions loaded in the schema")

    @classmethod
    def from_model(cls, availability: AvailabilityDTO) -> AvailabilityResource:
        return cls(
            status=availability.status,
            roles_loaded=availability.roles_loaded,
            permissions_loaded=availability.permissions_loaded,
        )
