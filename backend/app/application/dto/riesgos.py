"""DTOs publicos del ciclo de vida de los riesgos (HU-13)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class GestionRiesgoCommand:
    estado: str
    responsable: str | None
    fecha_objetivo: date | None
    decision: str | None
    decision_fecha: date | None
    notas: str | None
    nota_historial: str | None


@dataclass(frozen=True)
class RiesgoDTO:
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


@dataclass(frozen=True)
class HistorialRiesgoDTO:
    id: UUID
    usuario_id: UUID | None
    tipo: str
    nota: str | None
    estado_anterior: str | None
    estado_nuevo: str | None
    creado_en: datetime


@dataclass(frozen=True)
class RiesgoDetalleDTO:
    riesgo: RiesgoDTO
    historial: list[HistorialRiesgoDTO]


@dataclass(frozen=True)
class PaginaRiesgosDTO:
    datos: list[RiesgoDTO]
    pagina: int
    tamano: int
    total: int


@dataclass(frozen=True)
class ResumenRiesgosDTO:
    abiertos: int
    vencidos: int
    seguimientos_pendientes: int
    aceptaciones_vigentes: int
    requieren_atencion: list[RiesgoDTO]
    por_estado: dict[str, int]


@dataclass(frozen=True)
class SeguimientoCommand:
    nota: str
