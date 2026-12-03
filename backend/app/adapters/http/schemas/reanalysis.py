"""HTTP contracts for reanalysis (HU-10, T3).

These schemas are the API's **security boundary**: they define what the client
can see about reanalysis and comparison. Output resources use `snake_case`,
like `ActiveTemplateResource` and `JobResource`.

The status `motivo` and the two comparison messages are **informational**:
they warn, but do not block.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import ConfigDict

from app.adapters.http.schemas.base import ApiModel
from app.application.dto.reanalysis import (
    ComparacionAnalisisDTO,
    EstadoReanalisisDTO,
    ReanalisisDTO,
    RiesgoComparadoDTO,
)


class EnglishApiResource(ApiModel):
    """Serialize reanalysis resources using the public English aliases."""

    model_config = ConfigDict(serialize_by_alias=True)


class ReanalisisResource(EnglishApiResource):
    """The opened reanalysis: the new job and the template used."""

    model_config = ConfigDict(extra="forbid", serialize_by_alias=True)

    trabajo_id: UUID
    document_id: UUID
    plantilla_id: UUID
    plantilla_version: int

    @classmethod
    def from_dto(cls, dto: ReanalisisDTO) -> ReanalisisResource:
        return cls(
            trabajo_id=dto.trabajo_id,
            document_id=dto.document_id,
            plantilla_id=dto.plantilla_id,
            plantilla_version=dto.plantilla_version,
        )


class EstadoReanalisisResource(EnglishApiResource):
    """Whether the document can be reanalyzed, and why not (CA-04)."""

    model_config = ConfigDict(extra="forbid", serialize_by_alias=True)

    document_id: UUID
    se_puede_reanalizar: bool
    motivo: str | None
    plantilla_id_activa: UUID | None
    plantilla_version_activa: int | None
    plantilla_id_analisis: UUID | None
    plantilla_version_analisis: int | None

    @classmethod
    def from_dto(cls, dto: EstadoReanalisisDTO) -> EstadoReanalisisResource:
        return cls(
            document_id=dto.document_id,
            se_puede_reanalizar=dto.se_puede_reanalizar,
            motivo=dto.motivo,
            plantilla_id_activa=dto.plantilla_id_activa,
            plantilla_version_activa=dto.plantilla_version_activa,
            plantilla_id_analisis=dto.plantilla_id_analisis,
            plantilla_version_analisis=dto.plantilla_version_analisis,
        )


class RiesgoComparadoResource(EnglishApiResource):
    """A risk in the comparison."""

    model_config = ConfigDict(extra="forbid", serialize_by_alias=True)

    key: str
    titulo: str
    datos_cambiaron: bool

    @classmethod
    def from_dto(cls, dto: RiesgoComparadoDTO) -> RiesgoComparadoResource:
        return cls(
            key=dto.key,
            titulo=dto.titulo,
            datos_cambiaron=dto.datos_cambiaron,
        )


class ComparacionResource(EnglishApiResource):
    """The comparison between the current and previous analyses (CA-12)."""

    model_config = ConfigDict(extra="forbid", serialize_by_alias=True)

    campos_detectados_anterior: int
    campos_detectados_actual: int
    campos_perdidos: int
    persisten: list[RiesgoComparadoResource]
    nuevos: list[RiesgoComparadoResource]
    desaparecidos: list[RiesgoComparadoResource]
    plantillas_distintas: bool
    aviso: str | None
    advertencia_plantilla: str | None

    @classmethod
    def from_dto(cls, dto: ComparacionAnalisisDTO) -> ComparacionResource:
        return cls(
            campos_detectados_anterior=dto.campos_detectados_anterior,
            campos_detectados_actual=dto.campos_detectados_actual,
            campos_perdidos=dto.campos_perdidos,
            persisten=[RiesgoComparadoResource.from_dto(risk) for risk in dto.persisten],
            nuevos=[RiesgoComparadoResource.from_dto(risk) for risk in dto.nuevos],
            desaparecidos=[
                RiesgoComparadoResource.from_dto(risk) for risk in dto.desaparecidos
            ],
            plantillas_distintas=dto.plantillas_distintas,
            aviso=dto.aviso,
            advertencia_plantilla=dto.advertencia_plantilla,
        )
