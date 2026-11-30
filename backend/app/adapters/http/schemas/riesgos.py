"""Recursos y peticiones HTTP para HU-13."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.application.dto.riesgos import (
    GestionRiesgoCommand,
    HistorialRiesgoDTO,
    PentestCommand,
    PentestDTO,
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


class ActualizarPentestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    servicio: str = Field(min_length=1, max_length=200)
    version_servicio: str = Field(min_length=1, max_length=100)
    nombre_evaluacion: str = Field(min_length=1, max_length=255)
    owner_defecto_nombre: str = Field(min_length=1, max_length=200)
    owner_defecto_email: str = Field(min_length=3, max_length=320)
    fecha_reporte: date | None = None
    fecha_vencimiento: date | None = None

    def a_command(self) -> PentestCommand:
        return PentestCommand(**self.model_dump())


class PentestResource(BaseModel):
    documento_id: UUID
    servicio: str
    version_servicio: str
    nombre_evaluacion: str
    owner_defecto_nombre: str
    owner_defecto_email: str
    fecha_reporte: date | None
    fecha_vencimiento: date | None

    @classmethod
    def desde_dto(cls, dto: PentestDTO) -> PentestResource:
        return cls(**dto.__dict__)


class SeguimientoRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    nota: str = Field(min_length=1, max_length=4000)

    def a_command(self) -> SeguimientoCommand:
        return SeguimientoCommand(nota=self.nota)


class SeguimientoPentestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    documento_id: UUID
    riesgo_ids: list[UUID] = Field(min_length=1, max_length=200)
    nota: str = Field(min_length=1, max_length=10000)
    destinatarios: list[str] = Field(default_factory=list, max_length=50)


class SeguimientoPentestResource(BaseModel):
    seguimiento_id: UUID
    correo_estado: str


class VulnerabilidadSeguimientoResource(BaseModel):
    riesgo_id: UUID
    clave: str
    titulo: str


class SeguimientoPentestListadoResource(BaseModel):
    id: UUID
    documento_id: UUID
    usuario_id: UUID | None
    servicio: str | None
    version_servicio: str | None
    nombre_evaluacion: str | None
    documento_nombre: str
    nota: str
    destinatarios: list[str]
    correo_estado: str
    creado_en: datetime
    vulnerabilidades: list[VulnerabilidadSeguimientoResource]


class RegistrarRespuestaRiesgoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ruta_archivo: str = Field(min_length=1, max_length=512)
    nombre_archivo: str = Field(min_length=1, max_length=255)
    tamano_bytes: int = Field(gt=0, le=52428800)


class RespuestaRiesgoResource(BaseModel):
    id: UUID
    nombre_archivo: str
    ruta_archivo: str
    tamano_bytes: int
    creado_en: datetime


class RespuestaPentestResource(RespuestaRiesgoResource):
    riesgo_id: UUID
    clave: str
    titulo: str


class HistorialRiesgoResource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    usuario_id: UUID | None
    usuario_nombre: str | None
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
    servicio: str | None = None
    version_servicio: str | None = None
    nombre_evaluacion: str | None = None
    owner_defecto_nombre: str | None = None
    owner_defecto_email: str | None = None
    fecha_vencimiento_pentest: date | None = None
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
    por_pentest: list[ResumenPentestResource]

    @classmethod
    def desde_dto(cls, dto: ResumenRiesgosDTO) -> ResumenRiesgosResource:
        return cls(
            abiertos=dto.abiertos,
            vencidos=dto.vencidos,
            seguimientos_pendientes=dto.seguimientos_pendientes,
            aceptaciones_vigentes=dto.aceptaciones_vigentes,
            requieren_atencion=[RiesgoResource.desde_dto(x) for x in dto.requieren_atencion],
            por_estado=dto.por_estado,
            por_pentest=[ResumenPentestResource(**pentest.__dict__) for pentest in dto.por_pentest],
        )


class ResumenPentestResource(BaseModel):
    documento_id: UUID
    servicio: str | None
    version_servicio: str | None
    nombre_evaluacion: str
    documento_nombre: str
    owner: str | None
    fecha_vencimiento: date | None
    total_vulnerabilidades: int
    por_estado: dict[str, int]
