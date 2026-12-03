"""HTTP contracts for reanalysis (HU-10, T3).

These schemas are the API's **security boundary**: they define what the client
can see about reanalysis and comparison. Output resources use `snake_case`,
like `ActiveTemplateResource` and `JobResource`.

The status `reason` and the two comparison messages are **informational**:
they warn, but do not block.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import ConfigDict

from app.adapters.http.schemas.base import ApiModel
from app.application.dto.reanalysis import (
    AnalysisComparisonDTO,
    ComparedRiskDTO,
    ReanalysisDTO,
    ReanalysisStatusDTO,
)


class EnglishApiResource(ApiModel):
    """Serialize reanalysis resources using the public English aliases."""

    model_config = ConfigDict(serialize_by_alias=True)


class ReanalysisResource(EnglishApiResource):
    """The opened reanalysis: the new job and the template used."""

    model_config = ConfigDict(extra="forbid", serialize_by_alias=True)

    job_id: UUID
    document_id: UUID
    template_id: UUID
    template_version: int

    @classmethod
    def from_dto(cls, dto: ReanalysisDTO) -> ReanalysisResource:
        return cls(
            job_id=dto.job_id,
            document_id=dto.document_id,
            template_id=dto.template_id,
            template_version=dto.template_version,
        )


class ReanalysisStatusResource(EnglishApiResource):
    """Whether the document can be reanalyzed, and why not (CA-04)."""

    model_config = ConfigDict(extra="forbid", serialize_by_alias=True)

    document_id: UUID
    can_reanalyze: bool
    reason: str | None
    active_template_id: UUID | None
    active_template_version: int | None
    analysis_template_id: UUID | None
    analysis_template_version: int | None

    @classmethod
    def from_dto(cls, dto: ReanalysisStatusDTO) -> ReanalysisStatusResource:
        return cls(
            document_id=dto.document_id,
            can_reanalyze=dto.can_reanalyze,
            reason=dto.reason,
            active_template_id=dto.active_template_id,
            active_template_version=dto.active_template_version,
            analysis_template_id=dto.analysis_template_id,
            analysis_template_version=dto.analysis_template_version,
        )


class ComparedRiskResource(EnglishApiResource):
    """A risk in the comparison."""

    model_config = ConfigDict(extra="forbid", serialize_by_alias=True)

    key: str
    title: str
    data_changed: bool

    @classmethod
    def from_dto(cls, dto: ComparedRiskDTO) -> ComparedRiskResource:
        return cls(
            key=dto.key,
            title=dto.title,
            data_changed=dto.data_changed,
        )


class ComparisonResource(EnglishApiResource):
    """The comparison between the current and previous analyses (CA-12)."""

    model_config = ConfigDict(extra="forbid", serialize_by_alias=True)

    previous_fields: int
    current_fields: int
    lost_fields: int
    persisting: list[ComparedRiskResource]
    new: list[ComparedRiskResource]
    disappeared: list[ComparedRiskResource]
    different_templates: bool
    notice: str | None
    template_warning: str | None

    @classmethod
    def from_dto(cls, dto: AnalysisComparisonDTO) -> ComparisonResource:
        return cls(
            previous_fields=dto.previous_fields,
            current_fields=dto.current_fields,
            lost_fields=dto.lost_fields,
            persisting=[ComparedRiskResource.from_dto(risk) for risk in dto.persisting],
            new=[ComparedRiskResource.from_dto(risk) for risk in dto.new],
            disappeared=[ComparedRiskResource.from_dto(risk) for risk in dto.disappeared],
            different_templates=dto.different_templates,
            notice=dto.notice,
            template_warning=dto.template_warning,
        )
