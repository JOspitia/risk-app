"""Narrow public request and response schemas for saved risk criteria."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.domain.ports.saved_risk_views import FindingStatus, RiskViewFilters, SavedRiskView

SearchText = Annotated[str, StringConstraints(strict=True, max_length=256, pattern=r"^[^\x00]*$")]
ViewName = Annotated[
    str,
    StringConstraints(
        strict=True, strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00]+$"
    ),
]


class SavedRiskViewFilters(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    report_search: SearchText
    finding_search: SearchText
    finding_status: FindingStatus | None

    def to_criteria(self) -> RiskViewFilters:
        return RiskViewFilters(self.report_search, self.finding_search, self.finding_status)


class WriteSavedRiskViewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: ViewName
    filters: SavedRiskViewFilters


class SavedRiskViewResource(BaseModel):
    id: UUID
    name: str
    filters: SavedRiskViewFilters

    @classmethod
    def from_view(cls, view: SavedRiskView) -> SavedRiskViewResource:
        return cls(
            id=view.id,
            name=view.name,
            filters=SavedRiskViewFilters(
                report_search=view.filters.report_search,
                finding_search=view.filters.finding_search,
                finding_status=view.filters.finding_status,
            ),
        )
