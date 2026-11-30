"""Recursos y peticiones HTTP para HU-13."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.application.dto.riesgos import (
    GestionRiesgoCommand,
    HistorialRiesgoDTO,
    ResumenRiesgosDTO,
    RiesgoDetalleDTO,
    RiesgoDTO,
    SeguimientoCommand,
)


class GestionRiesgoRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    estado: str
    responsable: str | None = None
    fecha_objetivo: date | None = None
    decision: str | None = None
    decision_fecha: date | None = None
    notas: str | None = None
    nota_historial: str | None = None

    def a_command(self) -> GestionRiesgoCommand:
        return GestionRiesgoCommand(**self.model_dump())


class SeguimientoRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    nota: str = Field(min_length=1, max_length=4000)

    def a_command(self) -> SeguimientoCommand:
        return SeguimientoCommand(nota=self.nota)


class HistorialRiesgoResource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    usuario_id: UUID | None
    tipo: str
    nota: str | None
    estado_anterior: str | None
    estado_nuevo: str | None
    creado_en: datetime

    @classmethod
    def desde_dto(cls, dto: HistorialRiesgoDTO) -> HistorialRiesgoResource:
        return cls(**dto.__dict__)


class RiesgoResource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    documento_id: UUID
    documento_nombre: str
    analisis_id: UUID | None
    clave: str
    titulo: str
    descripcion: str | None
    confianza: str | None
    evidencia: dict[str, Any] | None
    datos: dict[str, Any]
    detectado_en_analisis: bool
    estado: str
    responsable: str | None
    fecha_objetivo: date | None
    decision: str | None
    decision_fecha: date | None
    notas: str | None
    vencido: bool
    creado_en: datetime
    actualizado_en: datetime

    @classmethod
    def desde_dto(cls, dto: RiesgoDTO) -> RiesgoResource:
        return cls(**dto.__dict__)


class RiesgoDetalleResource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    riesgo: RiesgoResource
    historial: list[HistorialRiesgoResource]

    @classmethod
    def desde_dto(cls, dto: RiesgoDetalleDTO) -> RiesgoDetalleResource:
        return cls(
            riesgo=RiesgoResource.desde_dto(dto.riesgo),
            historial=[HistorialRiesgoResource.desde_dto(x) for x in dto.historial],
        )


class ResumenRiesgosResource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    abiertos: int
    vencidos: int
    seguimientos_pendientes: int
    aceptaciones_vigentes: int
    requieren_atencion: list[RiesgoResource]
    por_estado: dict[str, int]

    @classmethod
    def desde_dto(cls, dto: ResumenRiesgosDTO) -> ResumenRiesgosResource:
        return cls(
            abiertos=dto.abiertos,
            vencidos=dto.vencidos,
            seguimientos_pendientes=dto.seguimientos_pendientes,
            aceptaciones_vigentes=dto.aceptaciones_vigentes,
            requieren_atencion=[RiesgoResource.desde_dto(x) for x in dto.requieren_atencion],
            por_estado=dto.por_estado,
        )
