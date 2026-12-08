"""HTTP resources and requests of the report template (ADR-90)."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from pydantic import ConfigDict, Field

from app.adapters.http.schemas.base import ApiModel
from app.application.dto.report import (
    ReportLayoutDTO,
    ReportWidgetDTO,
    WidgetResultDTO,
    WidgetRowDTO,
    WidgetRowsDTO,
    WidgetVisualDTO,
)


class WidgetVisualRequest(ApiModel):
    """How a widget is drawn, as the client asks for it."""

    model_config = ConfigDict(extra="forbid")

    type: str = Field(default="kpi", max_length=40)
    palette: str = Field(default="single", max_length=40)
    title: str | None = Field(default=None, max_length=80)
    show_title: bool = True
    background: str | None = Field(default=None, max_length=40)
    opacity: int | None = Field(default=None, ge=0, le=100)
    border_color: str | None = Field(default=None, max_length=40)
    border_width: int | None = Field(default=None, ge=0, le=4)
    border_sides: list[str] = Field(default_factory=list, max_length=4)
    border_radius: int | None = Field(default=None, ge=0, le=2)
    title_color: str | None = Field(default=None, max_length=40)
    show_labels: bool = False

    def to_dto(self) -> WidgetVisualDTO:
        return WidgetVisualDTO(
            type=self.type,
            palette=self.palette,
            title=self.title,
            show_title=self.show_title,
            background=self.background,
            opacity=self.opacity,
            border_color=self.border_color,
            border_width=self.border_width,
            border_sides=tuple(self.border_sides),
            border_radius=self.border_radius,
            title_color=self.title_color,
            show_labels=self.show_labels,
        )


class ReportWidgetRequest(ApiModel):
    """One widget of the report, as the client asks for it."""

    model_config = ConfigDict(extra="forbid")

    metric: str = Field(min_length=1, max_length=40)
    dimension: str = Field(default="none", max_length=40)
    scope: str = Field(default="organization", max_length=40)
    period_days: int = Field(default=0, ge=0, le=365)
    threshold_days: int = Field(default=0, ge=0, le=365)
    service: str | None = Field(default=None, max_length=120)
    visual: WidgetVisualRequest = Field(default_factory=WidgetVisualRequest)
    filters: dict[str, list[str]] = Field(default_factory=dict)
    sort: str = Field(default="value_desc", max_length=40)
    width: int = Field(default=2, ge=1, le=4)
    height: int = Field(default=2, ge=1, le=3)

    def to_dto(self) -> ReportWidgetDTO:
        visual = self.visual.to_dto()
        return ReportWidgetDTO(
            metric=self.metric,
            dimension=self.dimension,
            scope=self.scope,
            period_days=self.period_days,
            threshold_days=self.threshold_days,
            service=self.service,
            visual=visual,
            filters={field: tuple(values) for field, values in self.filters.items()},
            sort=self.sort,
            width=self.width,
            height=self.height,
        )


class ReportMetricsRequest(ApiModel):
    """The batch of widgets whose value the report needs."""

    model_config = ConfigDict(extra="forbid")

    widgets: list[ReportWidgetRequest] = Field(min_length=1, max_length=12)

    def to_dtos(self) -> list[ReportWidgetDTO]:
        return [widget.to_dto() for widget in self.widgets]


class ReportLayoutRequest(ApiModel):
    """The layout the user wants to keep."""

    model_config = ConfigDict(extra="forbid")

    widgets: list[ReportWidgetRequest] = Field(min_length=1, max_length=12)

    def to_dtos(self) -> list[ReportWidgetDTO]:
        return [widget.to_dto() for widget in self.widgets]


class WidgetDataRequest(ApiModel):
    """The widget whose underlying data the user asks for."""

    model_config = ConfigDict(extra="forbid")

    widget: ReportWidgetRequest
    limit: int = Field(default=50, ge=1, le=100)
    # The group of the chart the user pressed, when the widget is grouped
    # (ADR-93). Without it the answer is every row the widget counts.
    bucket: str | None = Field(default=None, max_length=120)


class WidgetVisualResource(ApiModel):
    """How a widget is drawn, as the client receives it."""

    type: str
    palette: str
    title: str | None
    show_title: bool
    background: str | None
    opacity: int | None
    border_color: str | None
    border_width: int | None
    border_sides: list[str]
    border_radius: int | None
    title_color: str | None
    show_labels: bool


class ReportWidgetResource(ApiModel):
    """One widget of the report, as the client receives it."""

    metric: str
    dimension: str
    scope: str
    period_days: int
    threshold_days: int
    service: str | None
    visual: WidgetVisualResource
    filters: dict[str, list[str]]
    sort: str
    width: int
    height: int


class MetricBucketResource(ApiModel):
    """One bucket of a grouped metric."""

    bucket: str
    count: int


class WidgetResultResource(ApiModel):
    """The value of one widget."""

    widget: ReportWidgetResource
    total: int
    truncated: bool
    buckets: list[MetricBucketResource]


class ReportMetricsResource(ApiModel):
    """The values of the requested widgets."""

    widgets: list[WidgetResultResource]


class ReportLayoutResource(ApiModel):
    """The layout of the report of the user."""

    widgets: list[ReportWidgetResource]
    is_default: bool


class WidgetRowResource(ApiModel):
    """One row behind a number."""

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


class WidgetRowsResource(ApiModel):
    """The rows behind a number, and whether the answer was cut."""

    rows: list[WidgetRowResource]
    truncated: bool


def visual_resource(visual: WidgetVisualDTO) -> WidgetVisualResource:
    """Translate the visual of a widget into its resource."""
    return WidgetVisualResource(
        type=visual.type,
        palette=visual.palette,
        title=visual.title,
        show_title=visual.show_title,
        background=visual.background,
        opacity=visual.opacity,
        border_color=visual.border_color,
        border_width=visual.border_width,
        border_sides=list(visual.border_sides),
        border_radius=visual.border_radius,
        title_color=visual.title_color,
        show_labels=visual.show_labels,
    )


def widget_resource(widget: ReportWidgetDTO) -> ReportWidgetResource:
    """Translate a widget into its resource."""
    return ReportWidgetResource(
        metric=widget.metric,
        dimension=widget.dimension,
        scope=widget.scope,
        period_days=widget.period_days,
        threshold_days=widget.threshold_days,
        service=widget.service,
        visual=visual_resource(widget.visual),
        filters={field: list(values) for field, values in widget.filters.items()},
        sort=widget.sort,
        width=widget.width,
        height=widget.height,
    )


def widget_result_resource(result: WidgetResultDTO) -> WidgetResultResource:
    """Translate the value of a widget into its resource."""
    return WidgetResultResource(
        widget=widget_resource(result.widget),
        total=result.total,
        truncated=result.truncated,
        buckets=[
            MetricBucketResource(bucket=bucket.bucket, count=bucket.count)
            for bucket in result.buckets
        ],
    )


def layout_resource(layout: ReportLayoutDTO) -> ReportLayoutResource:
    """Translate a layout into its resource."""
    return ReportLayoutResource(
        widgets=[widget_resource(widget) for widget in layout.widgets],
        is_default=layout.is_default,
    )


def row_resource(row: WidgetRowDTO) -> WidgetRowResource:
    """Translate a row of the underlying data into its resource."""
    return WidgetRowResource(
        id=row.id,
        key=row.key,
        title=row.title,
        status=row.status,
        assignee=row.assignee,
        target_date=row.target_date,
        service=row.service,
        service_version=row.service_version,
        severity=row.severity,
        score=row.score,
    )


def rows_resource(rows: WidgetRowsDTO) -> WidgetRowsResource:
    """Translate the underlying data of a widget into its resource."""
    return WidgetRowsResource(
        rows=[row_resource(row) for row in rows.rows],
        truncated=rows.truncated,
    )
