"""HTTP resources and requests for HU-13."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import ConfigDict, Field, field_serializer

from app.adapters.http.schemas.base import ApiModel
from app.application.dto.risks import (
    DashboardLayoutDTO,
    FollowUpCommand,
    ManageRiskCommand,
    MetricResultDTO,
    MetricWidgetDTO,
    PentestCommand,
    PentestDTO,
    RiskDetailDTO,
    RiskDTO,
    RiskHistoryDTO,
    RiskSummaryDTO,
)


class ManageRiskRequest(ApiModel):
    model_config = ConfigDict(extra="ignore")

    status: str = Field(alias="status")
    assignee: str | None = Field(default=None, alias="assignee")
    target_date: date | None = Field(default=None, alias="target_date")
    decision: str | None = None
    decision_at: date | None = Field(default=None, alias="decision_at")
    notes: str | None = Field(default=None, alias="notes")
    history_note: str | None = Field(default=None, alias="history_note")

    def to_command(self) -> ManageRiskCommand:
        values = self.model_dump()
        values["status"] = _STATUS_FROM_HTTP.get(values["status"], values["status"])
        values["decision"] = _DECISION_FROM_HTTP.get(values["decision"], values["decision"])
        return ManageRiskCommand(**values)


class UpdatePentestRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")

    service: str = Field(min_length=1, max_length=200, alias="service")
    service_version: str = Field(min_length=1, max_length=100, alias="service_version")
    evaluation_name: str = Field(min_length=1, max_length=255, alias="evaluation_name")
    default_owner_name: str = Field(min_length=1, max_length=200, alias="default_owner_name")
    default_owner_email: str = Field(min_length=3, max_length=320, alias="default_owner_email")
    report_date: date | None = Field(default=None, alias="report_date")
    due_date: date | None = Field(default=None, alias="due_date")

    def to_command(self) -> PentestCommand:
        return PentestCommand(**self.model_dump())


class PentestResource(ApiModel):
    document_id: UUID
    service: str
    service_version: str
    evaluation_name: str
    default_owner_name: str
    default_owner_email: str
    report_date: date | None
    due_date: date | None

    @classmethod
    def from_dto(cls, dto: PentestDTO) -> PentestResource:
        return cls(**dto.__dict__)


class FollowUpRequest(ApiModel):
    model_config = ConfigDict(extra="ignore")

    note: str = Field(min_length=1, max_length=4000, alias="note")

    def to_command(self) -> FollowUpCommand:
        return FollowUpCommand(note=self.note)


class PentestFollowUpRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")

    document_id: UUID = Field(alias="document_id")
    risk_ids: list[UUID] = Field(min_length=1, max_length=200, alias="risk_ids")
    note: str = Field(min_length=1, max_length=10000, alias="note")
    recipients: list[str] = Field(default_factory=list, max_length=50, alias="recipients")


class PentestFollowUpResource(ApiModel):
    follow_up_id: UUID = Field(serialization_alias="follow_up_id")
    email_status: str = Field(serialization_alias="email_status")


class FollowUpVulnerabilityResource(ApiModel):
    risk_id: UUID
    key: str
    title: str


class PentestFollowUpListResource(ApiModel):
    id: UUID
    document_id: UUID
    user_id: UUID | None
    service: str | None
    service_version: str | None
    evaluation_name: str | None
    document_name: str
    note: str
    recipients: list[str]
    email_status: str = Field(serialization_alias="email_status")
    created_at: datetime
    vulnerabilities: list[FollowUpVulnerabilityResource] = Field(
        serialization_alias="vulnerabilities"
    )


class RegisterRiskResponseRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")

    file_path: str = Field(min_length=1, max_length=512, alias="file_path")
    file_name: str = Field(min_length=1, max_length=255, alias="file_name")
    size_bytes: int = Field(gt=0, le=52428800, alias="size_bytes")


class RiskResponseResource(ApiModel):
    id: UUID
    file_name: str
    file_path: str
    size_bytes: int
    created_at: datetime


class PentestResponseResource(RiskResponseResource):
    risk_id: UUID
    key: str
    title: str


class RiskHistoryResource(ApiModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    user_id: UUID | None
    user_name: str | None
    type: str
    note: str | None
    previous_status: str | None
    new_status: str | None
    created_at: datetime

    @field_serializer("type")
    def serialize_history_type(self, value: str) -> str:
        return {"followup": "followup", "status": "status", "assignment": "assignment"}.get(
            value, value
        )

    @classmethod
    def from_dto(cls, dto: RiskHistoryDTO) -> RiskHistoryResource:
        return cls(**dto.__dict__)


class RiskResource(ApiModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    document_id: UUID
    document_name: str
    service: str | None = None
    service_version: str | None = None
    evaluation_name: str | None = None
    default_owner_name: str | None = None
    default_owner_email: str | None = None
    pentest_due_date: date | None = None
    analysis_id: UUID | None
    key: str
    title: str
    description: str | None
    confidence: str | None
    evidence: dict[str, Any] | None = Field(serialization_alias="evidence")
    data: dict[str, Any] = Field(serialization_alias="data")
    detected_in_analysis: bool = Field(serialization_alias="detected_in_analysis")
    status: str = Field(serialization_alias="status")
    assignee: str | None = Field(serialization_alias="assignee")
    target_date: date | None
    decision: str | None
    decision_at: date | None = Field(serialization_alias="decision_at")
    notes: str | None
    overdue: bool = Field(serialization_alias="overdue")
    created_at: datetime
    updated_at: datetime

    @field_serializer("evidence")
    def serialize_evidence(self, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is None:
            return None
        return {
            "pages": value.get("pages", []),
            "quote": value.get("quote", ""),
        }

    @classmethod
    def from_dto(cls, dto: RiskDTO) -> RiskResource:
        values = dict(dto.__dict__)
        values["status"] = _STATUS_TO_HTTP.get(dto.status, dto.status)
        values["decision"] = (
            _DECISION_TO_HTTP.get(dto.decision, dto.decision) if dto.decision is not None else None
        )
        return cls(**values)


class RiskDetailResource(ApiModel):
    model_config = ConfigDict(extra="forbid")

    risk: RiskResource
    history: list[RiskHistoryResource] = Field(serialization_alias="history")

    @classmethod
    def from_dto(cls, dto: RiskDetailDTO) -> RiskDetailResource:
        return cls(
            risk=RiskResource.from_dto(dto.risk),
            history=[RiskHistoryResource.from_dto(x) for x in dto.history],
        )


class RiskSummaryResource(ApiModel):
    model_config = ConfigDict(extra="forbid")

    open: int = Field(serialization_alias="open")
    overdue_count: int = Field(serialization_alias="overdue")
    pending_follow_ups: int = Field(serialization_alias="pending_follow_ups")
    current_acceptances: int = Field(serialization_alias="current_acceptances")
    requiring_attention: list[RiskResource] = Field(serialization_alias="requiring_attention")
    by_status: dict[str, int] = Field(serialization_alias="by_status")
    by_pentest: list[PentestSummaryResource] = Field(serialization_alias="by_pentest")

    @classmethod
    def from_dto(cls, dto: RiskSummaryDTO) -> RiskSummaryResource:
        return cls(
            open=dto.open,
            overdue_count=dto.overdue_count,
            pending_follow_ups=dto.pending_follow_ups,
            current_acceptances=dto.current_acceptances,
            requiring_attention=[RiskResource.from_dto(x) for x in dto.requiring_attention],
            by_status=dto.by_status,
            by_pentest=[PentestSummaryResource(**pentest.__dict__) for pentest in dto.by_pentest],
        )


class PentestSummaryResource(ApiModel):
    document_id: UUID
    service: str | None
    service_version: str | None
    evaluation_name: str
    document_name: str
    owner: str | None
    due_date: date | None
    total_vulnerabilities: int = Field(serialization_alias="total_vulnerabilities")
    by_status: dict[str, int] = Field(serialization_alias="by_status")


_STATUS_FROM_HTTP = {
    "open": "open",
    "in_remediation": "in_remediation",
    "pending_retest": "pending_retest",
    "pending_validation": "pending_validation",
    "accepted": "accepted",
    "closed": "closed",
}
_STATUS_TO_HTTP = {value: key for key, value in _STATUS_FROM_HTTP.items()}
_DECISION_FROM_HTTP = {"acceptance": "acceptance", "remediation": "remediation"}
_DECISION_TO_HTTP = {value: key for key, value in _DECISION_FROM_HTTP.items()}


# =============================================================================
# Interactive metrics workspace (ADR-88)
# =============================================================================


class MetricWidgetRequest(ApiModel):
    """One widget requested by the user of the workspace."""

    model_config = ConfigDict(extra="forbid")

    metric: str = Field(min_length=1, max_length=40, alias="metric")
    dimension: str = Field(default="none", max_length=40, alias="dimension")
    scope: str = Field(default="organization", max_length=40, alias="scope")
    period_days: int = Field(default=0, ge=0, le=365, alias="period_days")
    threshold_days: int = Field(default=0, ge=0, le=365, alias="threshold_days")
    service: str | None = Field(default=None, max_length=120, alias="service")

    def to_dto(self) -> MetricWidgetDTO:
        return MetricWidgetDTO(**self.model_dump())


class MetricsRequest(ApiModel):
    """The batch of widgets whose value the home needs."""

    model_config = ConfigDict(extra="forbid")

    widgets: list[MetricWidgetRequest] = Field(min_length=1, max_length=8, alias="widgets")

    def to_dtos(self) -> list[MetricWidgetDTO]:
        return [widget.to_dto() for widget in self.widgets]


class MetricWidgetResource(ApiModel):
    """One widget of the workspace, as the client receives it."""

    metric: str
    dimension: str
    scope: str
    period_days: int
    threshold_days: int
    service: str | None


class MetricBucketResource(ApiModel):
    """One bucket of a grouped metric."""

    bucket: str
    count: int


class MetricResultResource(ApiModel):
    """The value of one widget."""

    widget: MetricWidgetResource
    total: int
    truncated: bool
    buckets: list[MetricBucketResource]


class MetricsResource(ApiModel):
    """The values of the requested widgets."""

    widgets: list[MetricResultResource]


class DashboardLayoutRequest(ApiModel):
    """The layout the user wants to keep."""

    model_config = ConfigDict(extra="forbid")

    widgets: list[MetricWidgetRequest] = Field(min_length=1, max_length=8, alias="widgets")

    def to_dtos(self) -> list[MetricWidgetDTO]:
        return [widget.to_dto() for widget in self.widgets]


class DashboardLayoutResource(ApiModel):
    """The layout of the home of the user."""

    widgets: list[MetricWidgetResource]
    is_default: bool


def widget_resource(widget: MetricWidgetDTO) -> MetricWidgetResource:
    return MetricWidgetResource(
        metric=widget.metric,
        dimension=widget.dimension,
        scope=widget.scope,
        period_days=widget.period_days,
        threshold_days=widget.threshold_days,
        service=widget.service,
    )


def metric_result_resource(result: MetricResultDTO) -> MetricResultResource:
    return MetricResultResource(
        widget=widget_resource(result.widget),
        total=result.total,
        truncated=result.truncated,
        buckets=[
            MetricBucketResource(bucket=bucket.bucket, count=bucket.count)
            for bucket in result.buckets
        ],
    )


def layout_resource(layout: DashboardLayoutDTO) -> DashboardLayoutResource:
    return DashboardLayoutResource(
        widgets=[widget_resource(widget) for widget in layout.widgets],
        is_default=layout.is_default,
    )
