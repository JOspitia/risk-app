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

from app.domain.services.analysis_comparison import ComparedRisk, Comparison


@dataclass(frozen=True)
class ComparedRiskDTO:
    """A risk in the comparison."""

    key: str
    title: str
    data_changed: bool


@dataclass(frozen=True)
class AnalysisComparisonDTO:
    """Comparison between the current and previous analyses (CA-12)."""

    previous_fields: int
    current_fields: int
    lost_fields: int
    persisting: tuple[ComparedRiskDTO, ...]
    new: tuple[ComparedRiskDTO, ...]
    disappeared: tuple[ComparedRiskDTO, ...]
    different_templates: bool
    notice: str | None
    template_warning: str | None


@dataclass(frozen=True)
class ReanalysisDTO:
    """The opened reanalysis: the new job and the template used."""

    job_id: UUID
    document_id: UUID
    template_id: UUID
    template_version: int


@dataclass(frozen=True)
class ReanalysisStatusDTO:
    """Whether the document can be reanalyzed, and if not, why (CA-04).

    `reason` is `None` when it can; otherwise it is one of:
    `document_not_archived`, `document_in_progress`, `active_template_not_found`,
    `document_without_analysis`, or `template_unchanged`.
    """

    document_id: UUID
    can_reanalyze: bool
    reason: str | None
    active_template_id: UUID | None
    active_template_version: int | None
    analysis_template_id: UUID | None
    analysis_template_version: int | None


def comparison_to_dto(comparison: Comparison) -> AnalysisComparisonDTO:
    """Map the domain comparison to the output DTO.

    Build the two informational messages here: the notice about fewer fields
    (CA-07) and the warning about different templates (CA-12).
    """
    notice: str | None = None
    if comparison.lost_fields > 0:
        notice = (
            f"Reanalysis detected {comparison.lost_fields} fewer fields than the previous analysis"
        )

    warning: str | None = None
    if comparison.different_templates:
        warning = (
            "Templates differ, so vulnerabilities were extracted using different "
            "criteria and a missing vulnerability may no longer be "
            "requested by the new template"
        )

    return AnalysisComparisonDTO(
        previous_fields=comparison.previous_fields,
        current_fields=comparison.current_fields,
        lost_fields=comparison.lost_fields,
        persisting=tuple(_risk_to_dto(risk) for risk in comparison.persisting),
        new=tuple(_risk_to_dto(risk) for risk in comparison.new),
        disappeared=tuple(_risk_to_dto(risk) for risk in comparison.disappeared),
        different_templates=comparison.different_templates,
        notice=notice,
        template_warning=warning,
    )


def _risk_to_dto(risk: ComparedRisk) -> ComparedRiskDTO:
    """Map a compared risk to the output DTO."""
    return ComparedRiskDTO(
        key=risk.key,
        title=risk.title,
        data_changed=risk.data_changed,
    )
