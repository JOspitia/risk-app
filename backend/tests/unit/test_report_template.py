"""The report template respects the contract of its widgets (ADR-90)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.application.audit.context import AuditContext
from app.application.dto.report import ReportWidgetDTO, WidgetVisualDTO
from app.application.use_cases.reports import (
    GetReportLayout,
    QueryReportMetrics,
    QueryWidgetRows,
    default_layout,
    widget_from_payload,
    widget_to_payload,
)
from app.domain.errors import DomainValidationError, ForbiddenError
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

USER_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORG_ID = UUID("c41a0000-0000-4000-8000-000000000001")


def _context(permissions: tuple[str, ...] = ("documents.view",)) -> AuditContext:
    return AuditContext(
        user_id=USER_ID,
        name="Ana Test",
        organization_id=ORG_ID,
        permissions=Permissions(permissions),
    )


class FakeMetricsRepository:
    """A repository that answers what the test needs."""

    def __init__(self, payload: dict[str, Any] | None = None) -> None:
        self.payload = payload or {"total": 3, "buckets": [], "truncated": False}
        self.count_calls: list[dict[str, Any]] = []
        self.row_calls: list[dict[str, Any]] = []

    async def count_metrics(self, **arguments: Any) -> dict[str, Any]:
        self.count_calls.append(arguments)
        return self.payload

    async def metric_rows(self, **arguments: Any) -> list[dict[str, Any]]:
        self.row_calls.append(arguments)
        return [
            {
                "id": "3ad2a179-04be-4023-86ff-9bfb0660adf7",
                "finding_key": "R.1",
                "title": "A finding",
                "status": "open",
                "service": "API",
                "service_version": "2",
                "severity": "High",
                "score": 7.5,
                "assignee": None,
                "target_date": "2026-12-01",
            }
        ]


class FakeLayoutRepository:
    """A repository that keeps the layout in memory."""

    def __init__(self, layout: list[dict[str, Any]] | None = None) -> None:
        self.layout = layout
        self.saved: list[dict[str, Any]] = []

    async def get_layout(self, user_id: UUID) -> dict[str, Any] | None:
        return {"layout": self.layout} if self.layout is not None else None

    async def save_layout(
        self, user_id: UUID, organization_id: UUID, layout: list[dict[str, Any]]
    ) -> None:
        self.saved.append(layout)


def _visual(**overrides: Any) -> WidgetVisualDTO:
    values: dict[str, Any] = {
        "type": "kpi",
        "palette": "single",
        "title": None,
        "show_title": True,
        "background": None,
        "opacity": None,
        "border_color": None,
        "border_width": None,
        "border_sides": (),
        "border_radius": None,
        "title_color": None,
        "show_labels": False,
    }
    values.update(overrides)
    return WidgetVisualDTO(**values)


def _widget(**overrides: Any) -> ReportWidgetDTO:
    values: dict[str, Any] = {
        "metric": "open",
        "dimension": "none",
        "scope": "organization",
        "period_days": 0,
        "threshold_days": 0,
        "service": None,
        "visual": _visual(),
        "filters": {},
        "sort": "value_desc",
        "width": 1,
        "height": 1,
    }
    values.update(overrides)
    return ReportWidgetDTO(**values)


async def test_a_stored_widget_without_a_visual_keeps_the_defaults() -> None:
    widget = widget_from_payload({"metric": "open"})

    assert widget.visual.type == "kpi"
    assert widget.visual.palette == "single"
    assert widget.visual.show_title is True
    assert widget.filters == {}
    assert widget.sort == "value_desc"


async def test_a_stored_visual_keeps_the_defaults_it_does_not_set() -> None:
    widget = widget_from_payload(
        {"metric": "open", "visual": {"type": "donut", "title": "By status"}}
    )

    assert widget.visual.type == "donut"
    assert widget.visual.title == "By status"
    assert widget.visual.palette == "single"
    assert widget.visual.border_sides == ()


async def test_a_widget_survives_the_round_trip() -> None:
    widget = _widget(
        dimension="status",
        visual=_visual(type="bar_horizontal", palette="category", title="Open"),
        filters={"status": ("open", "in_remediation")},
        sort="label_asc",
        width=2,
        height=2,
    )

    restored = widget_from_payload(widget_to_payload(widget))

    assert restored == widget


async def test_the_buckets_follow_the_sort_of_the_widget() -> None:
    repository = FakeMetricsRepository(
        {
            "total": 9,
            "truncated": False,
            "buckets": [
                {"bucket": "Beta", "count": 5},
                {"bucket": "Alpha", "count": 7},
            ],
        }
    )
    use_case = QueryReportMetrics(repository)

    ascending = await use_case.execute(_context(), [_widget(sort="value_asc")])
    assert [bucket.bucket for bucket in ascending[0].buckets] == ["Beta", "Alpha"]

    by_label = await use_case.execute(_context(), [_widget(sort="label_asc")])
    assert [bucket.bucket for bucket in by_label[0].buckets] == ["Alpha", "Beta"]


async def test_a_widget_outside_the_contract_is_rejected() -> None:
    repository = FakeMetricsRepository()
    use_case = QueryReportMetrics(repository)

    with pytest.raises(DomainValidationError):
        await use_case.execute(
            _context(), [_widget(visual=_visual(type="spiral"))]
        )


async def test_an_unknown_filter_field_is_rejected() -> None:
    repository = FakeMetricsRepository()
    use_case = QueryReportMetrics(repository)

    with pytest.raises(DomainValidationError):
        await use_case.execute(
            _context(), [_widget(filters={"invented": ("value",)})]
        )


async def test_the_metrics_need_the_permission_to_see_the_documents() -> None:
    repository = FakeMetricsRepository()
    use_case = QueryReportMetrics(repository)

    with pytest.raises(ForbiddenError):
        await use_case.execute(_context(permissions=()), [_widget()])


async def test_the_rows_are_bounded_by_the_limit_of_the_request() -> None:
    repository = FakeMetricsRepository()
    use_case = QueryWidgetRows(repository)

    rows = await use_case.execute(_context(), _widget(), limit=500)

    assert repository.row_calls[0]["limit"] == 100
    assert len(rows.rows) == 1
    assert rows.rows[0].key == "R.1"
    assert rows.rows[0].target_date is not None


async def test_the_drill_down_asks_for_the_rows_of_the_group_that_was_pressed() -> None:
    repository = FakeMetricsRepository()
    use_case = QueryWidgetRows(repository)

    await use_case.execute(_context(), _widget(dimension="service"), bucket="Web")

    assert repository.row_calls[0]["dimension"] == "service"
    assert repository.row_calls[0]["bucket"] == "Web"


async def test_the_rows_of_a_widget_without_a_group_are_the_rows_of_the_whole_widget() -> None:
    repository = FakeMetricsRepository()
    use_case = QueryWidgetRows(repository)

    await use_case.execute(_context(), _widget(dimension="status"))

    assert repository.row_calls[0]["dimension"] == "status"
    assert repository.row_calls[0]["bucket"] is None


async def test_a_group_of_a_widget_that_does_not_group_is_rejected() -> None:
    use_case = QueryWidgetRows(FakeMetricsRepository())

    with pytest.raises(DomainValidationError):
        await use_case.execute(_context(), _widget(), bucket="Web")


async def test_a_group_the_dimension_cannot_produce_is_rejected() -> None:
    use_case = QueryWidgetRows(FakeMetricsRepository())

    with pytest.raises(DomainValidationError):
        await use_case.execute(_context(), _widget(dimension="age"), bucket="0-3 days")
    with pytest.raises(DomainValidationError):
        await use_case.execute(_context(), _widget(dimension="service"), bucket="   ")


async def test_a_layout_that_does_not_match_the_contract_falls_back_to_the_default() -> None:
    repository = FakeLayoutRepository([{"metric": "open", "visual": {"type": "spiral"}}])
    use_case = GetReportLayout(repository)

    layout = await use_case.execute(_context())

    assert layout.is_default is True
    assert len(layout.widgets) == len(default_layout())


async def test_a_layout_without_widgets_falls_back_to_the_default() -> None:
    repository = FakeLayoutRepository([])
    use_case = GetReportLayout(repository)

    layout = await use_case.execute(_context())

    assert layout.is_default is True
    assert [widget.metric for widget in layout.widgets] == [
        widget.metric for widget in default_layout()
    ]


async def test_the_default_board_shows_every_chart_type() -> None:
    widgets = default_layout()

    assert len(widgets) == 12
    assert all(widget.filters == {} for widget in widgets)
    assert {widget.visual.type for widget in widgets} == {
        "kpi",
        "bar",
        "bar_horizontal",
        "bar_stacked",
        "donut",
        "line",
        "area",
        "heatmap",
        "table",
    }
    # The board opens with one chart over the whole width of the canvas, and
    # two charts at half the width below it (ADR-92).
    assert widgets[0].visual.type == "area"
    assert (widgets[0].width, widgets[0].height) == (4, 2)
    assert [widget.visual.type for widget in widgets[1:3]] == ["bar", "bar_horizontal"]
    assert all(widget.width == 2 for widget in widgets[1:3])
    # The four indicators of the home stay on the board, as numbers.
    assert [widget.metric for widget in widgets[3:7]] == [
        "open",
        "overdue",
        "pending_follow_up",
        "acceptance",
    ]
    assert all(widget.visual.type == "kpi" for widget in widgets[3:7])


async def test_the_default_board_orders_the_ages_from_the_youngest() -> None:
    ages = [widget for widget in default_layout() if widget.dimension == "age"]

    assert [widget.visual.type for widget in ages] == ["area", "line"]
    assert all(widget.sort == "label_asc" for widget in ages)


async def test_the_buckets_of_age_are_ordered_by_age_and_not_by_name() -> None:
    repository = FakeMetricsRepository(
        {
            "total": 6,
            "truncated": False,
            "buckets": [
                {"bucket": "more than 90 days", "count": 1},
                {"bucket": "31-90 days", "count": 2},
                {"bucket": "0-7 days", "count": 2},
                {"bucket": "8-30 days", "count": 1},
            ],
        }
    )
    use_case = QueryReportMetrics(repository)
    widget = _widget(dimension="age", sort="label_asc")

    results = await use_case.execute(_context(), [widget])

    assert [bucket.bucket for bucket in results[0].buckets] == [
        "0-7 days",
        "8-30 days",
        "31-90 days",
        "more than 90 days",
    ]
