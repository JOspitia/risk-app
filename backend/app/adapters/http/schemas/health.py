"""HTTP resources for service health.

The resource is the **security boundary**: it determines which fields are
exposed. The readiness probe returns **system catalog** counts (loaded roles
and permissions), not personal data such as emails, assigned roles, or
documents.
"""

from __future__ import annotations

from pydantic import Field

from app.adapters.http.schemas.base import ApiModel
from app.application.dto.health import DisponibilidadDTO


class DisponibilidadResource(ApiModel):
    """Service availability data exposed to the client."""

    status: str = Field(description="`ok` when the service can receive traffic")
    roles_cargados: int = Field(description="Number of roles loaded in the schema")
    permisos_cargados: int = Field(description="Number of permissions loaded in the schema")

    @classmethod
    def from_model(cls, disponibilidad: DisponibilidadDTO) -> DisponibilidadResource:
        return cls(
            status=disponibilidad.status,
            roles_cargados=disponibilidad.roles_cargados,
            permisos_cargados=disponibilidad.permisos_cargados,
        )
