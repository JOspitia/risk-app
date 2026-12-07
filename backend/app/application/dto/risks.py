"""Public DTOs for the risk lifecycle (HU-13)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class ManageRiskCommand:
    status: str
    assignee: str | None
    target_date: date | None
    decision: str | None
    decision_at: date | None
    notes: str | None
    history_note: str | None


@dataclass(frozen=True)
class PentestDTO:
    document_id: UUID
    service: str
    service_version: str
    evaluation_name: str
    default_owner_name: str
    default_owner_email: str
    report_date: date | None
    due_date: date | None


@dataclass(frozen=True)
class PentestCommand:
    service: str
    service_version: str
    evaluation_name: str
    default_owner_name: str
    default_owner_email: str
    report_date: date | None
    due_date: date | None


@dataclass(frozen=True)
class RiskDTO:
    id: UUID
    document_id: UUID
    document_name: str
    service: str | None
    service_version: str | None
    evaluation_name: str | None
    default_owner_name: str | None
    default_owner_email: str | None
    pentest_due_date: date | None
    analysis_id: UUID | None
    key: str
    title: str
    description: str | None
    confidence: str | None
    evidence: dict[str, Any] | None
    data: dict[str, Any]
    detected_in_analysis: bool
    status: str
    assignee: str | None
    target_date: date | None
    decision: str | None
    decision_at: date | None
    notes: str | None
    overdue: bool
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class RiskHistoryDTO:
    id: UUID
    user_id: UUID | None
    user_name: str | None
    type: str
    note: str | None
    previous_status: str | None
    new_status: str | None
    created_at: datetime


@dataclass(frozen=True)
class RiskDetailDTO:
    risk: RiskDTO
    history: list[RiskHistoryDTO]


@dataclass(frozen=True)
class RiskPageDTO:
    data: list[RiskDTO]
    page: int
    size: int
    total: int


@dataclass(frozen=True)
class RiskSummaryDTO:
    open: int
    overdue_count: int
    pending_follow_ups: int
    current_acceptances: int
    requiring_attention: list[RiskDTO]
    by_status: dict[str, int]
    by_pentest: list[PentestSummaryDTO]


@dataclass(frozen=True)
class PentestSummaryDTO:
    document_id: UUID
    service: str | None
    service_version: str | None
    evaluation_name: str
    document_name: str
    owner: str | None
    due_date: date | None
    total_vulnerabilities: int
    by_status: dict[str, int]


@dataclass(frozen=True)
class FollowUpCommand:
    note: str


@dataclass(frozen=True)
class MetricWidgetDTO:
    """One widget of the metrics workspace (ADR-88)."""

    metric: str
    dimension: str
    scope: str
    period_days: int
    threshold_days: int
    service: str | None


@dataclass(frozen=True)
class MetricBucketDTO:
    """One bucket of a grouped metric."""

    bucket: str
    count: int


@dataclass(frozen=True)
class MetricResultDTO:
    """The value of one widget: the total, the buckets and the truncation flag."""

    widget: MetricWidgetDTO
    total: int
    truncated: bool
    buckets: list[MetricBucketDTO]


@dataclass(frozen=True)
class DashboardLayoutDTO:
    """The layout of the home of a user, and whether it is the default one."""

    widgets: list[MetricWidgetDTO]
    is_default: bool
