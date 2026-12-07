"""Public DTOs of the report template (ADR-90)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from uuid import UUID


@dataclass(frozen=True)
class WidgetVisualDTO:
    """How a widget is drawn: its type, its palette and its style overrides."""

    type: str
    palette: str
    title: str | None
    show_title: bool
    background: str | None
    opacity: int | None
    border_color: str | None
    border_width: int | None
    border_sides: tuple[str, ...]
    border_radius: int | None
    title_color: str | None
    show_labels: bool


@dataclass(frozen=True)
class ReportWidgetDTO:
    """One widget of the report: its data, its visual and its interaction."""

    metric: str
    dimension: str
    scope: str
    period_days: int
    threshold_days: int
    service: str | None
    visual: WidgetVisualDTO
    filters: dict[str, tuple[str, ...]]
    sort: str
    width: int
    height: int


@dataclass(frozen=True)
class MetricBucketDTO:
    """One bucket of a grouped metric."""

    bucket: str
    count: int


@dataclass(frozen=True)
class WidgetResultDTO:
    """The value of one widget: the total, the buckets and the truncation flag."""

    widget: ReportWidgetDTO
    total: int
    truncated: bool
    buckets: list[MetricBucketDTO]


@dataclass(frozen=True)
class WidgetRowDTO:
    """One row behind a number: the underlying data of a widget."""

    id: UUID
    key: str
    title: str
    status: str
    assignee: str | None
    target_date: date | None
    service: str | None
    service_version: str | None
    severity: str | None
    score: float | None


@dataclass(frozen=True)
class WidgetRowsDTO:
    """The rows behind a number, and whether the answer was cut."""

    rows: list[WidgetRowDTO]
    truncated: bool


@dataclass(frozen=True)
class ReportLayoutDTO:
    """The layout of the report of a user, and whether it is the default one."""

    widgets: list[ReportWidgetDTO]
    is_default: bool
