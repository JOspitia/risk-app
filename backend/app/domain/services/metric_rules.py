"""Rules of the interactive metrics workspace (ADR-88).

The workspace turns the indicator block of the home into widgets the user
arranges: a metric, a dimension, a scope, a period and a threshold. The
allowed values live here, in the domain, so the API, the database function and
the frontend agree on one contract.

The metric semantics are the semantics of `risk_rules.py`: a finding is
overdue when its target date passed, an acceptance is current while it did not
expire, and a follow-up of the current month covers the month.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.errors import DomainValidationError

METRICS = (
    "open",
    "overdue",
    "pending_follow_up",
    "acceptance",
    "closed",
    "unassigned",
)
DIMENSIONS = (
    "none",
    "status",
    "service",
    "service_version",
    "assignee",
    "age",
)
SCOPES = ("organization", "mine")
PERIODS = (0, 30, 90, 365)
MAX_WIDGETS = 8
MAX_THRESHOLD_DAYS = 365


@dataclass(frozen=True)
class MetricWidget:
    """One widget of the metrics workspace."""

    metric: str
    dimension: str = "none"
    scope: str = "organization"
    period_days: int = 0
    threshold_days: int = 0
    service: str | None = None


def default_layout() -> list[MetricWidget]:
    """Return the default layout of the home: the generic metrics of the platform.

    The first four widgets are the indicators of ADR-79: open vulnerabilities,
    overdue, pending follow-ups, and active acceptances. Two grouped widgets
    follow: the state of the work, and where the risk is concentrated.

    Every widget of this layout is **generic**: it answers something that
    matters to anybody who uses the platform, and none of them needs a
    configuration to be understood. It is the equivalent of the generic system
    template: it works for an organization that never configured anything.
    """
    return [
        MetricWidget(metric="open"),
        MetricWidget(metric="overdue"),
        MetricWidget(metric="pending_follow_up"),
        MetricWidget(metric="acceptance"),
        MetricWidget(metric="open", dimension="status"),
        MetricWidget(metric="open", dimension="service"),
    ]


def validate_widget(widget: MetricWidget) -> None:
    """Reject a widget outside the contract."""
    if widget.metric not in METRICS:
        raise DomainValidationError(f"Unknown metric: {widget.metric}")
    if widget.dimension not in DIMENSIONS:
        raise DomainValidationError(f"Unknown dimension: {widget.dimension}")
    if widget.scope not in SCOPES:
        raise DomainValidationError(f"Unknown scope: {widget.scope}")
    if widget.period_days not in PERIODS:
        raise DomainValidationError(f"Unknown period: {widget.period_days}")
    if not 0 <= widget.threshold_days <= MAX_THRESHOLD_DAYS:
        raise DomainValidationError(
            f"The threshold must be between 0 and {MAX_THRESHOLD_DAYS} days"
        )
    if widget.service is not None and len(widget.service) > 120:
        raise DomainValidationError("The service name is too long")


def validate_layout(widgets: list[MetricWidget]) -> None:
    """Reject a layout that is empty or too long, or that holds an invalid widget."""
    if not widgets:
        raise DomainValidationError("The layout needs at least one widget")
    if len(widgets) > MAX_WIDGETS:
        raise DomainValidationError(f"The layout accepts at most {MAX_WIDGETS} widgets")
    for widget in widgets:
        validate_widget(widget)
