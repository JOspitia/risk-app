"""Contratos HTTP del reanálisis (HU-10, T3).

Son la **frontera de seguridad** de la API: lo que el cliente ve del
reanálisis y de la comparacion. Los recursos de salida usan `snake_case`,
como `PlantillaActivaResource` y `TrabajoResource`.

El `motivo` del estado y los dos mensajes de la comparacion son
**informativos**: avisan, no bloquean.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.application.dto.reanalisis import (
    ComparacionAnalisisDTO,
    EstadoReanalisisDTO,
    ReanalisisDTO,
    RiesgoComparadoDTO,
)


class ReanalisisResource(BaseModel):
    """El reanálisis abierto: el trabajo nuevo y la plantilla que se uso."""

    model_config = ConfigDict(extra="forbid")

    trabajo_id: UUID
    documento_id: UUID
    plantilla_id: UUID
    plantilla_version: int

    @classmethod
    def desde_dto(cls, dto: ReanalisisDTO) -> ReanalisisResource:
        return cls(
            trabajo_id=dto.trabajo_id,
            documento_id=dto.documento_id,
            plantilla_id=dto.plantilla_id,
            plantilla_version=dto.plantilla_version,
        )


class EstadoReanalisisResource(BaseModel):
    """Si el documento se puede reanalizar, y por que no (CA-04)."""

    model_config = ConfigDict(extra="forbid")

    documento_id: UUID
    se_puede_reanalizar: bool
    motivo: str | None
    plantilla_id_activa: UUID | None
    plantilla_version_activa: int | None
    plantilla_id_analisis: UUID | None
    plantilla_version_analisis: int | None

    @classmethod
    def desde_dto(cls, dto: EstadoReanalisisDTO) -> EstadoReanalisisResource:
        return cls(
            documento_id=dto.documento_id,
            se_puede_reanalizar=dto.se_puede_reanalizar,
            motivo=dto.motivo,
            plantilla_id_activa=dto.plantilla_id_activa,
            plantilla_version_activa=dto.plantilla_version_activa,
            plantilla_id_analisis=dto.plantilla_id_analisis,
            plantilla_version_analisis=dto.plantilla_version_analisis,
        )


class RiesgoComparadoResource(BaseModel):
    """Un riesgo de la comparacion."""

    model_config = ConfigDict(extra="forbid")

    clave: str
    titulo: str
    datos_cambiaron: bool

    @classmethod
    def desde_dto(cls, dto: RiesgoComparadoDTO) -> RiesgoComparadoResource:
        return cls(
            clave=dto.clave,
            titulo=dto.titulo,
            datos_cambiaron=dto.datos_cambiaron,
        )


class ComparacionResource(BaseModel):
    """La comparacion entre el analisis vigente y el anterior (CA-12)."""

    model_config = ConfigDict(extra="forbid")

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
    def desde_dto(cls, dto: ComparacionAnalisisDTO) -> ComparacionResource:
        return cls(
            campos_detectados_anterior=dto.campos_detectados_anterior,
            campos_detectados_actual=dto.campos_detectados_actual,
            campos_perdidos=dto.campos_perdidos,
            persisten=[RiesgoComparadoResource.desde_dto(riesgo) for riesgo in dto.persisten],
            nuevos=[RiesgoComparadoResource.desde_dto(riesgo) for riesgo in dto.nuevos],
            desaparecidos=[
                RiesgoComparadoResource.desde_dto(riesgo) for riesgo in dto.desaparecidos
            ],
            plantillas_distintas=dto.plantillas_distintas,
            aviso=dto.aviso,
            advertencia_plantilla=dto.advertencia_plantilla,
        )
