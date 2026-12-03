"""HTTP contracts for extraction templates.

The resource is **the security boundary**: it determines which fields are
exposed. The client receives what it needs from the template (name, version,
active status, organization, instruction, and schema) and **no** internal
data: neither `eliminado_en`, the `creado_en` of the edited version, nor
analysis-history rows.

**Values sent by the client and ignored by the backend.** `version` and
`activa` are not part of the request body; the server assigns them (CE-01,
CE-02). The edit request accepts and ignores `nombre` because editing does
not rename a template: it creates a new version with the same name (HU-11, S2).

**`esquema` is an arbitrary JSON object.** The backend validates it against
the subset supported by the engine and returns 422 naming the unsupported
construct (SP-03).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from app.adapters.http.schemas.base import ApiModel
from app.application.dto.templates import (
    CrearPlantillaCommand,
    EditarPlantillaCommand,
    OpcionFiltroPlantillaDTO,
    PlantillaDetalleDTO,
    PlantillaResourceDTO,
    PlantillaVersionDTO,
)
from app.application.use_cases.templates import PlantillaActivaDTO
from app.domain.services.template_schema_validation import MAX_TEMPLATE_INSTRUCTION_LENGTH


class PlantillaActivaResource(ApiModel):
    """The template the browser uses to build the prompt and schema.

    This is the API security boundary: expose only what the client needs, not
    the internal `organizacion_id` or `nombre`.
    """

    model_config = ConfigDict(extra="forbid")

    plantilla_id: UUID
    version: int
    instruccion: str
    esquema: dict[str, Any]

    @classmethod
    def from_dto(cls, dto: PlantillaActivaDTO) -> PlantillaActivaResource:
        return cls(
            plantilla_id=dto.plantilla_id,
            version=dto.version,
            instruccion=dto.instruccion,
            esquema=dto.esquema,
        )


class PlantillaResource(ApiModel):
    """A template as seen by the client.

    A null `organizacion_id` identifies a system template. `es_del_sistema`
    states this explicitly so the interface does not need to interpret null
    (EC-02).
    """

    model_config = ConfigDict(extra="forbid")

    plantilla_id: UUID = Field(description="Identifier of the displayed version")
    name: str
    version: int = Field(description="Template version")
    active: bool = Field(description="True if this version is in use")
    organization_id: UUID | None = Field(
        description="Template organization. Null identifies a system template"
    )
    es_del_sistema: bool
    instruccion: str
    esquema: dict[str, Any]

    @classmethod
    def from_dto(cls, dto: PlantillaResourceDTO) -> PlantillaResource:
        return cls(
            plantilla_id=dto.plantilla_id,
            name=dto.name,
            version=dto.version,
            active=dto.active,
            organization_id=dto.organization_id,
            es_del_sistema=dto.es_del_sistema,
            instruccion=dto.instruccion,
            esquema=dto.esquema,
        )


class OpcionFiltroPlantillaResource(ApiModel):
    """Template version associated with zero or more visible analyses."""

    model_config = ConfigDict(extra="forbid")

    plantilla_id: UUID
    name: str
    version: int
    active: bool
    es_del_sistema: bool
    analysis: int = Field(
        alias="analyses", description="Visible analyses that used this version"
    )

    @classmethod
    def from_dto(cls, dto: OpcionFiltroPlantillaDTO) -> OpcionFiltroPlantillaResource:
        return cls(
            plantilla_id=dto.plantilla_id,
            name=dto.name,
            version=dto.version,
            active=dto.active,
            es_del_sistema=dto.es_del_sistema,
            analyses=dto.analysis,
        )


class PlantillaVersionResource(ApiModel):
    """A version in a template's history.

    `analisis` is the number of analyses that used this version. Deactivating
    a version does not delete analyses: they remain queryable and show which
    version they used (CA-07, S11).
    """

    model_config = ConfigDict(extra="forbid")

    version: int
    active: bool
    instruccion: str
    esquema: dict[str, Any]
    analysis: int = Field(alias="analyses", description="Analyses that used this version")
    creado_en: datetime | None = None

    @classmethod
    def from_dto(cls, dto: PlantillaVersionDTO) -> PlantillaVersionResource:
        return cls(
            version=dto.version,
            active=dto.active,
            instruccion=dto.instruccion,
            esquema=dto.esquema,
            analyses=dto.analysis,
            creado_en=dto.creado_en,
        )


class PlantillaDetalleResource(ApiModel):
    """A template and its version history, from newest to oldest."""

    model_config = ConfigDict(extra="forbid")

    plantilla_id: UUID
    name: str
    version: int = Field(description="Active version, or the latest version if none is active")
    active: bool
    organization_id: UUID | None
    es_del_sistema: bool
    versiones: list[PlantillaVersionResource] = Field(alias="versions")

    @classmethod
    def from_dto(cls, dto: PlantillaDetalleDTO) -> PlantillaDetalleResource:
        return cls(
            plantilla_id=dto.plantilla_id,
            name=dto.name,
            version=dto.version,
            active=dto.active,
            organization_id=dto.organization_id,
            es_del_sistema=dto.es_del_sistema,
            versions=[PlantillaVersionResource.from_dto(version) for version in dto.versiones],
        )


class _PlantillaWriteRequest(ApiModel):
    """Base that discards only server-assigned control fields."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def ignorar_campos_controlados(cls, values: Any) -> Any:
        """Ignore authoritative metadata without accepting misspelled fields."""
        if not isinstance(values, dict):
            return values
        return {
            key: value
            for key, value in values.items()
            if key not in {
                "version",
                "activa",
                "active",
                "organizacion_id",
                "organization_id",
            }
        }


class CrearPlantillaRequest(_PlantillaWriteRequest):
    """Request body for creating a template.

    Ignore client-supplied `version`, `activa`, and `organizacion_id`: the
    server assigns them or derives them from the actor's context (CE-01, CE-04).

    `instruccion` has a coarse limit here and a precise limit in the domain:
    `MAX_TEMPLATE_INSTRUCTION_LENGTH` (4000) is enforced, and the backend returns 422
    with code `instruccion_plantilla_invalida` (SP-05).
    """

    name: str = Field(min_length=1, max_length=120)
    instruccion: str = Field(
        min_length=1,
        max_length=20000,
        description=(
            "Extraction instruction. The backend enforces a maximum of "
            f"{MAX_TEMPLATE_INSTRUCTION_LENGTH} caracteres"
        ),
    )
    esquema: dict[str, Any] = Field(
        description="JSON Schema for the fields requested from the model"
    )

    def to_command(self) -> CrearPlantillaCommand:
        """Map the request to the use-case command."""
        return CrearPlantillaCommand(
            name=self.name,
            instruccion=self.instruccion,
            esquema=self.esquema,
        )


class EditarPlantillaRequest(_PlantillaWriteRequest):
    """Request body for editing a template.

    `nombre` is accepted and **ignored**: editing creates a new version of
    the same template, not a template with a different name (HU-11, S2).
    """

    name: str | None = Field(
        default=None,
        max_length=120,
        description="Accepted and IGNORED: editing does not change the name",
    )
    instruccion: str = Field(
        min_length=1,
        max_length=20000,
        description=(
            "Extraction instruction. The backend enforces a maximum of "
            f"{MAX_TEMPLATE_INSTRUCTION_LENGTH} caracteres"
        ),
    )
    esquema: dict[str, Any] = Field(
        description="JSON Schema for the fields requested from the model"
    )

    def to_command(self) -> EditarPlantillaCommand:
        """Map the request to the use-case command."""
        return EditarPlantillaCommand(
            instruccion=self.instruccion,
            esquema=self.esquema,
            name=self.name,
        )
