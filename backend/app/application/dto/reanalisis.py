"""DTO de salida del reanálisis (HU-10, T2).

Los DTOs son **datos puros**: no son modelos de Pydantic y no conocen HTTP.
El adaptador de entrada los convierte en `Resource`, que si es el contrato
de la API.

Los dos mensajes que arma este modulo son **informativos** (CA-07 y CA-12):
avisan, no bloquean y no revierten. El aviso dice que se detectaron menos
campos que en el analisis anterior; la advertencia dice que las plantillas
fueron distintas, asi que un riesgo desaparecido puede ser que la plantilla
nueva no lo pida.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.domain.services.comparacion_analisis import Comparacion, RiesgoComparado


@dataclass(frozen=True)
class RiesgoComparadoDTO:
    """Un riesgo de la comparacion."""

    clave: str
    titulo: str
    datos_cambiaron: bool


@dataclass(frozen=True)
class ComparacionAnalisisDTO:
    """La comparacion entre el analisis vigente y el anterior (CA-12)."""

    campos_detectados_anterior: int
    campos_detectados_actual: int
    campos_perdidos: int
    persisten: tuple[RiesgoComparadoDTO, ...]
    nuevos: tuple[RiesgoComparadoDTO, ...]
    desaparecidos: tuple[RiesgoComparadoDTO, ...]
    plantillas_distintas: bool
    aviso: str | None
    advertencia_plantilla: str | None


@dataclass(frozen=True)
class ReanalisisDTO:
    """El reanálisis abierto: el trabajo nuevo y la plantilla que se uso."""

    trabajo_id: UUID
    documento_id: UUID
    plantilla_id: UUID
    plantilla_version: int


@dataclass(frozen=True)
class EstadoReanalisisDTO:
    """Si el documento se puede reanalisar, y por que no (CA-04).

    `motivo` es `None` cuando se puede, y si no es uno de estos:
    `documento_no_archivado`, `documento_en_proceso`, `sin_plantilla_activa`,
    `documento_sin_analisis` o `plantilla_sin_cambio`.
    """

    documento_id: UUID
    se_puede_reanalizar: bool
    motivo: str | None
    plantilla_id_activa: UUID | None
    plantilla_version_activa: int | None
    plantilla_id_analisis: UUID | None
    plantilla_version_analisis: int | None


def comparacion_a_dto(comparacion: Comparacion) -> ComparacionAnalisisDTO:
    """La comparacion del dominio, al DTO de salida.

    Aqui se arman los dos mensajes informativos: el aviso de la caida de
    campos (CA-07) y la advertencia de las plantillas distintas (CA-12).
    """
    aviso: str | None = None
    if comparacion.campos_perdidos > 0:
        aviso = (
            f"El reanálisis detectó {comparacion.campos_perdidos} campos "
            "obligatorios menos que el análisis anterior"
        )

    advertencia: str | None = None
    if comparacion.plantillas_distintas:
        advertencia = (
            "El reanálisis usó una plantilla distinta: los riesgos se extrajeron "
            "con criterios distintos, así que un riesgo desaparecido puede ser que "
            "la plantilla nueva no lo pida"
        )

    return ComparacionAnalisisDTO(
        campos_detectados_anterior=comparacion.campos_anterior,
        campos_detectados_actual=comparacion.campos_actual,
        campos_perdidos=comparacion.campos_perdidos,
        persisten=tuple(_riesgo_a_dto(riesgo) for riesgo in comparacion.persisten),
        nuevos=tuple(_riesgo_a_dto(riesgo) for riesgo in comparacion.nuevos),
        desaparecidos=tuple(_riesgo_a_dto(riesgo) for riesgo in comparacion.desaparecidos),
        plantillas_distintas=comparacion.plantillas_distintas,
        aviso=aviso,
        advertencia_plantilla=advertencia,
    )


def _riesgo_a_dto(riesgo: RiesgoComparado) -> RiesgoComparadoDTO:
    """Un riesgo comparado, al DTO de salida."""
    return RiesgoComparadoDTO(
        clave=riesgo.clave,
        titulo=riesgo.titulo,
        datos_cambiaron=riesgo.datos_cambiaron,
    )
