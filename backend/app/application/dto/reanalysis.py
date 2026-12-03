"""Output DTOs for reanalysis (HU-10, T2).

DTOs are **plain data**: they are not Pydantic models and do not know about
HTTP. The input adapter converts them into `Resource`, which is the API
contract.

The two messages built by this module are **informational** (CA-07 and CA-12):
they notify but do not block or roll back. The notice reports fewer detected
fields than in the previous analysis; the warning reports that the templates
differ, so a missing risk may simply not be requested by the new template.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.domain.services.analysis_comparison import Comparacion, RiesgoComparado


@dataclass(frozen=True)
class RiesgoComparadoDTO:
    """A risk in the comparison."""

    key: str
    titulo: str
    datos_cambiaron: bool


@dataclass(frozen=True)
class ComparacionAnalisisDTO:
    """Comparison between the current and previous analyses (CA-12)."""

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
    """The opened reanalysis: the new job and the template used."""

    trabajo_id: UUID
    document_id: UUID
    plantilla_id: UUID
    plantilla_version: int


@dataclass(frozen=True)
class EstadoReanalisisDTO:
    """Whether the document can be reanalyzed, and if not, why (CA-04).

    `motivo` is `None` when it can; otherwise it is one of:
    `document_not_archived`, `document_in_progress`, `active_template_not_found`,
    `document_without_analysis`, or `template_unchanged`.
    """

    document_id: UUID
    se_puede_reanalizar: bool
    motivo: str | None
    plantilla_id_activa: UUID | None
    plantilla_version_activa: int | None
    plantilla_id_analisis: UUID | None
    plantilla_version_analisis: int | None


def comparacion_a_dto(comparacion: Comparacion) -> ComparacionAnalisisDTO:
    """Map the domain comparison to the output DTO.

    Build the two informational messages here: the notice about fewer fields
    (CA-07) and the warning about different templates (CA-12).
    """
    aviso: str | None = None
    if comparacion.campos_perdidos > 0:
        aviso = (
            f"Reanalysis detected {comparacion.campos_perdidos} fewer fields "
            "than the previous analysis"
        )

    advertencia: str | None = None
    if comparacion.plantillas_distintas:
        advertencia = (
            "Templates differ, so vulnerabilities were extracted using different "
            "criteria and a missing vulnerability may no longer be "
            "requested by the new template"
        )

    return ComparacionAnalisisDTO(
        campos_detectados_anterior=comparacion.campos_anterior,
        campos_detectados_actual=comparacion.campos_actual,
        campos_perdidos=comparacion.campos_perdidos,
        persisten=tuple(_riesgo_a_dto(risk) for risk in comparacion.persisten),
        nuevos=tuple(_riesgo_a_dto(risk) for risk in comparacion.nuevos),
        desaparecidos=tuple(_riesgo_a_dto(risk) for risk in comparacion.desaparecidos),
        plantillas_distintas=comparacion.plantillas_distintas,
        aviso=aviso,
        advertencia_plantilla=advertencia,
    )


def _riesgo_a_dto(risk: RiesgoComparado) -> RiesgoComparadoDTO:
    """Map a compared risk to the output DTO."""
    return RiesgoComparadoDTO(
        key=risk.key,
        titulo=risk.titulo,
        datos_cambiaron=risk.datos_cambiaron,
    )
