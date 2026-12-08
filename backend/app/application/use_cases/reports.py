"""Use cases of the report template (ADR-90).

The report is a grid of widgets. Each widget counts something, and the user
arranges it: the data behind it, the way it is drawn, and the filters it
applies. The counts happen in the database; this layer asks, validates, and
translates.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.application.audit.context import AuditContext
from app.application.dto.report import (
    MetricBucketDTO,
    ReportLayoutDTO,
    ReportWidgetDTO,
    WidgetResultDTO,
    WidgetRowDTO,
    WidgetRowsDTO,
    WidgetVisualDTO,
)
from app.domain.errors import DomainValidationError, ForbiddenError
from app.domain.ports.reports import DashboardLayoutRepository, ReportMetricsRepository
from app.domain.services import report_rules
from app.domain.services.risk_rules import date_from_value

VIEW_DOCUMENTS_PERMISSION = "documents.view"
MAX_ROWS = 100
DEFAULT_ROWS = 50


def _text(payload: dict[str, Any], key: str, default: str) -> str:
    """Read a string of the stored payload, with the default of the contract."""
    value = payload.get(key)
    return default if value is None else str(value)


def _optional_text(payload: dict[str, Any], key: str) -> str | None:
    """Read an optional string of the stored payload."""
    value = payload.get(key)
    return None if value is None else str(value)


def _number(payload: dict[str, Any], key: str, default: int) -> int:
    """Read a number of the stored payload, rejecting a value that is not one."""
    value = payload.get(key)
    if value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError) as error:
        raise DomainValidationError(f"{key} must be a number") from error


def _optional_number(payload: dict[str, Any], key: str) -> int | None:
    """Read an optional number of the stored payload."""
    value = payload.get(key)
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError) as error:
        raise DomainValidationError(f"{key} must be a number") from error


def _visual_from_payload(payload: Any) -> WidgetVisualDTO:
    """Read the visual of a widget, with the defaults of the contract.

    A stored layout that predates the visual keeps working: the missing
    attributes take the default of the design system.
    """
    data = payload if isinstance(payload, dict) else {}
    sides = data.get("border_sides")
    return WidgetVisualDTO(
        type=_text(data, "type", "kpi"),
        palette=_text(data, "palette", "single"),
        title=_optional_text(data, "title"),
        show_title=bool(data.get("show_title", True)),
        background=_optional_text(data, "background"),
        opacity=_optional_number(data, "opacity"),
        border_color=_optional_text(data, "border_color"),
        border_width=_optional_number(data, "border_width"),
        border_sides=tuple(str(side) for side in sides) if isinstance(sides, list) else (),
        border_radius=_optional_number(data, "border_radius"),
        title_color=_optional_text(data, "title_color"),
        show_labels=bool(data.get("show_labels", False)),
    )


def _filters_from_payload(payload: Any) -> dict[str, tuple[str, ...]]:
    """Read the filters of a widget: a field and the values it accepts."""
    if not isinstance(payload, dict):
        return {}
    filters: dict[str, tuple[str, ...]] = {}
    for field, values in payload.items():
        if isinstance(values, (list, tuple)):
            filters[str(field)] = tuple(str(value) for value in values)
    return filters


def widget_from_payload(payload: dict[str, Any]) -> ReportWidgetDTO:
    """Read a widget from the stored layout."""
    return ReportWidgetDTO(
        metric=_text(payload, "metric", ""),
        dimension=_text(payload, "dimension", "none"),
        scope=_text(payload, "scope", "organization"),
        period_days=_number(payload, "period_days", 0),
        threshold_days=_number(payload, "threshold_days", 0),
        service=_optional_text(payload, "service"),
        visual=_visual_from_payload(payload.get("visual")),
        filters=_filters_from_payload(payload.get("filters")),
        sort=_text(payload, "sort", "value_desc"),
        width=_number(payload, "width", 2),
        height=_number(payload, "height", 2),
    )


def widget_to_payload(widget: ReportWidgetDTO) -> dict[str, Any]:
    """Write a widget into the stored layout."""
    return {
        "metric": widget.metric,
        "dimension": widget.dimension,
        "scope": widget.scope,
        "period_days": widget.period_days,
        "threshold_days": widget.threshold_days,
        "service": widget.service,
        "visual": {
            "type": widget.visual.type,
            "palette": widget.visual.palette,
            "title": widget.visual.title,
            "show_title": widget.visual.show_title,
            "background": widget.visual.background,
            "opacity": widget.visual.opacity,
            "border_color": widget.visual.border_color,
            "border_width": widget.visual.border_width,
            "border_sides": list(widget.visual.border_sides),
            "border_radius": widget.visual.border_radius,
            "title_color": widget.visual.title_color,
            "show_labels": widget.visual.show_labels,
        },
        "filters": {field: list(values) for field, values in widget.filters.items()},
        "sort": widget.sort,
        "width": widget.width,
        "height": widget.height,
    }


def _domain_widget(widget: ReportWidgetDTO) -> report_rules.ReportWidget:
    """Translate a widget into the domain widget, to validate it."""
    return report_rules.ReportWidget(
        metric=widget.metric,
        dimension=widget.dimension,
        scope=widget.scope,
        period_days=widget.period_days,
        threshold_days=widget.threshold_days,
        service=widget.service,
        visual=report_rules.WidgetVisual(
            type=widget.visual.type,
            palette=widget.visual.palette,
            title=widget.visual.title,
            show_title=widget.visual.show_title,
            background=widget.visual.background,
            opacity=widget.visual.opacity,
            border_color=widget.visual.border_color,
            border_width=widget.visual.border_width,
            border_sides=widget.visual.border_sides,
            border_radius=widget.visual.border_radius,
            title_color=widget.visual.title_color,
            show_labels=widget.visual.show_labels,
        ),
        filters=tuple((field, values) for field, values in widget.filters.items()),
        sort=widget.sort,
        width=widget.width,
        height=widget.height,
    )


def _count_arguments(widget: ReportWidgetDTO) -> dict[str, Any]:
    """The arguments of the aggregate of one widget."""
    return {
        **_row_arguments(widget),
        "dimension": widget.dimension,
    }


def _row_arguments(widget: ReportWidgetDTO) -> dict[str, Any]:
    """The arguments of the rows behind a widget: the same ones, without grouping."""
    return {
        "metric": widget.metric,
        "scope": widget.scope,
        "period_days": widget.period_days,
        "threshold_days": widget.threshold_days,
        "service": widget.service,
        "filters": {field: list(values) for field, values in widget.filters.items()},
    }


def _sorted_buckets(
    buckets: list[MetricBucketDTO], sort: str, dimension: str
) -> list[MetricBucketDTO]:
    """Order the buckets of a widget the way the widget asks for.

    The buckets of `age` are a fixed sequence, and the alphabet is not that
    sequence: `31-90 days` sorts before `8-30 days` by name. A label sort of
    that dimension therefore orders by the age of the bucket, so a line over
    the ages reads from the youngest to the oldest.
    """
    if dimension == "age" and sort in {"label_asc", "label_desc"}:
        return sorted(
            buckets,
            key=lambda bucket: (report_rules.age_position(bucket.bucket), bucket.bucket),
            reverse=sort == "label_desc",
        )
    if sort == "value_asc":
        return sorted(buckets, key=lambda bucket: (bucket.count, bucket.bucket))
    if sort == "label_asc":
        return sorted(buckets, key=lambda bucket: bucket.bucket.lower())
    if sort == "label_desc":
        return sorted(buckets, key=lambda bucket: bucket.bucket.lower(), reverse=True)
    return buckets


def _row_from_payload(row: dict[str, Any]) -> WidgetRowDTO:
    """Read one row of the underlying data."""
    score = row.get("score")
    target_date = row.get("target_date")
    return WidgetRowDTO(
        id=UUID(str(row["id"])),
        key=str(row.get("finding_key") or ""),
        title=str(row.get("title") or ""),
        status=str(row.get("status") or ""),
        assignee=row.get("assignee"),
        target_date=date_from_value(target_date),
        service=row.get("service"),
        service_version=row.get("service_version"),
        severity=row.get("severity"),
        score=float(score) if isinstance(score, (int, float)) else None,
    )


def _board_widget(
    metric: str,
    dimension: str,
    chart_type: str,
    palette: str,
    sort: str = "value_desc",
    width: int | None = None,
    height: int | None = None,
) -> ReportWidgetDTO:
    """One widget of the default board: a number, or a chart of two cells.

    The size can be given explicitly, so a widget of the board can take the
    whole width of the canvas or half of it (ADR-92).
    """
    grouped = dimension != "none"
    visual = report_rules.default_visual()
    return ReportWidgetDTO(
        metric=metric,
        dimension=dimension,
        scope="organization",
        period_days=0,
        threshold_days=0,
        service=None,
        visual=WidgetVisualDTO(
            type=chart_type,
            palette=palette,
            title=visual.title,
            show_title=visual.show_title,
            background=visual.background,
            opacity=visual.opacity,
            border_color=visual.border_color,
            border_width=visual.border_width,
            border_sides=visual.border_sides,
            border_radius=visual.border_radius,
            title_color=visual.title_color,
            show_labels=visual.show_labels,
        ),
        filters={},
        sort=sort,
        width=width if width is not None else (2 if grouped else 1),
        height=height if height is not None else (2 if grouped else 1),
    )


def default_layout() -> list[ReportWidgetDTO]:
    """Return the default board of the report (ADR-91, amended by ADR-92).

    The board a user sees before configuring anything is **generic and
    complete**, and it opens with the shape a reader expects from an analytics
    home: **one chart that takes the whole width of the canvas, and two charts
    at half the width below it**. The rest of the board keeps the four
    indicators of ADR-79 as numbers, and one widget of every other chart type,
    each answering a question that matters to anybody who uses the platform.

    | Widget | Type | Size | What it answers |
    |---|---|---|---|
    | Open by age | area | full width | How old the open backlog is |
    | Open by status | column | half | How the open work is distributed by state |
    | Open by service | horizontal bar | half | Where the open work is concentrated |
    | Open vulnerabilities | number | quarter | How much work is open |
    | Overdue | number | quarter | What passed its target date |
    | Pending follow-ups | number | quarter | What needs a follow-up this month |
    | Active acceptances | number | quarter | What is accepted and still valid |
    | Overdue by service | stacked column | half | How the overdue total is made of its services |
    | Pending follow-ups by owner | donut | half | Who carries the follow-ups |
    | Closed by age | line | half | How old the closed work is |
    | Open by version | heatmap | half | Which versions concentrate the open work |
    | Closed by service | table | half | What was closed, with its exact numbers |

    Every widget can be changed, resized, reordered, or removed in the studio,
    and the user keeps their own board.
    """
    return [
        # The first thing the reader sees: the profile of the open backlog,
        # over the whole width of the canvas.
        _board_widget("open", "age", "area", "single", sort="label_asc", width=4, height=2),
        # Two charts at half the width, right below it.
        _board_widget("open", "status", "bar", "single", width=2, height=2),
        _board_widget("open", "service", "bar_horizontal", "single", width=2, height=2),
        # The four indicators of the home, as numbers.
        _board_widget("open", "none", "kpi", "single"),
        _board_widget("overdue", "none", "kpi", "single"),
        _board_widget("pending_follow_up", "none", "kpi", "single"),
        _board_widget("acceptance", "none", "kpi", "single"),
        _board_widget("overdue", "service", "bar_stacked", "category"),
        _board_widget("pending_follow_up", "assignee", "donut", "category"),
        # The ages are a sequence: the label sort of the `age` dimension orders
        # them from the youngest to the oldest, so the line reads as a profile.
        _board_widget("closed", "age", "line", "single", sort="label_asc"),
        _board_widget("open", "service_version", "heatmap", "sequential"),
        _board_widget("closed", "service", "table", "single"),
    ]


@dataclass(frozen=True)
class QueryReportMetrics:
    """Count the findings of every widget of the report (ADR-90)."""

    metrics: ReportMetricsRepository

    async def execute(
        self, ctx: AuditContext, widgets: list[ReportWidgetDTO]
    ) -> list[WidgetResultDTO]:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        if not widgets:
            return []
        for widget in widgets:
            report_rules.validate_widget(_domain_widget(widget))
        payloads = await asyncio.gather(
            *(self.metrics.count_metrics(**_count_arguments(widget)) for widget in widgets)
        )
        results: list[WidgetResultDTO] = []
        for widget, payload in zip(widgets, payloads, strict=True):
            data = payload if isinstance(payload, dict) else {}
            buckets = data.get("buckets")
            results.append(
                WidgetResultDTO(
                    widget=widget,
                    total=int(data.get("total") or 0),
                    truncated=bool(data.get("truncated")),
                    buckets=_sorted_buckets(
                        [
                            MetricBucketDTO(
                                bucket=str(bucket.get("bucket", "")),
                                count=int(bucket.get("count") or 0),
                            )
                            for bucket in (buckets if isinstance(buckets, list) else [])
                            if isinstance(bucket, dict)
                        ],
                        widget.sort,
                        widget.dimension,
                    ),
                )
            )
        return results


@dataclass(frozen=True)
class QueryWidgetRows:
    """Return the rows behind the number of a widget (ADR-90).

    A drill-down asks for the rows of **one group** of the chart, so the group
    is optional: without it the answer is every row the widget counts (ADR-93).
    """

    metrics: ReportMetricsRepository

    async def execute(
        self,
        ctx: AuditContext,
        widget: ReportWidgetDTO,
        limit: int = DEFAULT_ROWS,
        bucket: str | None = None,
    ) -> WidgetRowsDTO:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        report_rules.validate_widget(_domain_widget(widget))
        report_rules.validate_bucket(widget.dimension, bucket)
        bounded = min(max(limit, 1), MAX_ROWS)
        rows = await self.metrics.metric_rows(
            **_row_arguments(widget),
            dimension=widget.dimension,
            bucket=bucket,
            limit=bounded,
        )
        return WidgetRowsDTO(
            rows=[_row_from_payload(row) for row in rows],
            truncated=len(rows) >= bounded,
        )


@dataclass(frozen=True)
class GetReportLayout:
    """Return the layout of the report of the user, or the default one."""

    layouts: DashboardLayoutRepository

    async def execute(self, ctx: AuditContext) -> ReportLayoutDTO:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        row = await self.layouts.get_layout(_require_user(ctx))
        payload = row.get("layout") if row else None
        widgets = (
            [widget_from_payload(item) for item in payload if isinstance(item, dict)]
            if isinstance(payload, list)
            else []
        )
        if not widgets:
            return ReportLayoutDTO(
                widgets=default_layout(),
                is_default=True,
            )
        try:
            report_rules.validate_layout([_domain_widget(widget) for widget in widgets])
        except DomainValidationError:
            # A stored layout that no longer matches the contract is replaced
            # by the default one instead of breaking the report.
            return ReportLayoutDTO(widgets=default_layout(), is_default=True)
        return ReportLayoutDTO(widgets=widgets, is_default=False)


@dataclass(frozen=True)
class SaveReportLayout:
    """Store the layout of the report of the user."""

    layouts: DashboardLayoutRepository

    async def execute(self, ctx: AuditContext, widgets: list[ReportWidgetDTO]) -> ReportLayoutDTO:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        report_rules.validate_layout([_domain_widget(widget) for widget in widgets])
        await self.layouts.save_layout(
            _require_user(ctx),
            _require_organization(ctx),
            [widget_to_payload(widget) for widget in widgets],
        )
        return ReportLayoutDTO(widgets=widgets, is_default=False)


@dataclass(frozen=True)
class ResetReportLayout:
    """Restore the default layout of the report of the user."""

    layouts: DashboardLayoutRepository

    async def execute(self, ctx: AuditContext) -> ReportLayoutDTO:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        widgets = default_layout()
        await self.layouts.save_layout(
            _require_user(ctx),
            _require_organization(ctx),
            [widget_to_payload(widget) for widget in widgets],
        )
        return ReportLayoutDTO(widgets=widgets, is_default=True)


def _require_user(ctx: AuditContext) -> UUID:
    """Return the authenticated user of the request."""
    if ctx.user_id is None:
        raise ForbiddenError("The request has no authenticated user")
    return ctx.user_id


def _require_organization(ctx: AuditContext) -> UUID:
    """Return the organization of the request."""
    if ctx.organization_id is None:
        raise ForbiddenError("The user does not belong to an organization")
    return ctx.organization_id
