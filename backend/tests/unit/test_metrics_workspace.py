"""The metrics workspace respects the contract of its widgets (ADR-88)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.application.audit.context import AuditContext
from app.application.dto.risks import MetricWidgetDTO
from app.application.use_cases.risks import (
    GetDashboardLayout,
    QueryRiskMetrics,
    ResetDashboardLayout,
    SaveDashboardLayout,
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


def _widget(metric: str = "open", **overrides: Any) -> MetricWidgetDTO:
    values: dict[str, Any] = {
        "metric": metric,
        "dimension": "none",
        "scope": "organization",
        "period_days": 0,
        "threshold_days": 0,
        "service": None,
    }
    values.update(overrides)
    return MetricWidgetDTO(**values)


class FakeMetricsRepository:
    def __init__(self, payload: dict[str, Any] | None = None) -> None:
        self.payload = payload or {"total": 0, "truncated": False, "buckets": []}
        self.calls: list[dict[str, Any]] = []

    async def count_metrics(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        return self.payload


class FakeLayoutRepository:
    def __init__(self, stored: dict[str, Any] | None = None) -> None:
        self.stored = stored
        self.saved: tuple[UUID, UUID, list[dict[str, Any]]] | None = None

    async def get_layout(self, user_id: UUID) -> dict[str, Any] | None:
        return self.stored

    async def save_layout(
        self, user_id: UUID, organization_id: UUID, layout: list[dict[str, Any]]
    ) -> None:
        self.saved = (user_id, organization_id, layout)


@pytest.mark.asyncio
async def test_query_metrics_requires_the_view_permission() -> None:
    use_case = QueryRiskMetrics(FakeMetricsRepository())

    with pytest.raises(ForbiddenError):
        await use_case.execute(_context(permissions=()), [_widget()])


@pytest.mark.asyncio
async def test_query_metrics_rejects_an_unknown_metric() -> None:
    use_case = QueryRiskMetrics(FakeMetricsRepository())

    with pytest.raises(DomainValidationError):
        await use_case.execute(_context(), [_widget(metric="invented")])


@pytest.mark.asyncio
async def test_query_metrics_rejects_an_unknown_dimension() -> None:
    use_case = QueryRiskMetrics(FakeMetricsRepository())

    with pytest.raises(DomainValidationError):
        await use_case.execute(_context(), [_widget(dimension="colour")])


@pytest.mark.asyncio
async def test_query_metrics_maps_the_buckets_and_the_total() -> None:
    repository = FakeMetricsRepository(
        {
            "total": 7,
            "truncated": True,
            "buckets": [{"bucket": "open", "count": 5}, {"bucket": "closed", "count": 2}],
        }
    )
    use_case = QueryRiskMetrics(repository)

    results = await use_case.execute(_context(), [_widget(dimension="status")])

    assert len(results) == 1
    assert results[0].total == 7
    assert results[0].truncated is True
    assert [(bucket.bucket, bucket.count) for bucket in results[0].buckets] == [
        ("open", 5),
        ("closed", 2),
    ]
    assert repository.calls[0]["dimension"] == "status"


@pytest.mark.asyncio
async def test_query_metrics_accepts_an_empty_batch() -> None:
    repository = FakeMetricsRepository()
    use_case = QueryRiskMetrics(repository)

    assert await use_case.execute(_context(), []) == []
    assert repository.calls == []


@pytest.mark.asyncio
async def test_save_layout_rejects_an_empty_layout() -> None:
    use_case = SaveDashboardLayout(FakeLayoutRepository())

    with pytest.raises(DomainValidationError):
        await use_case.execute(_context(), [])


@pytest.mark.asyncio
async def test_save_layout_rejects_more_than_eight_widgets() -> None:
    use_case = SaveDashboardLayout(FakeLayoutRepository())

    with pytest.raises(DomainValidationError):
        await use_case.execute(_context(), [_widget() for _ in range(9)])


@pytest.mark.asyncio
async def test_save_layout_persists_the_widgets() -> None:
    repository = FakeLayoutRepository()
    use_case = SaveDashboardLayout(repository)
    widgets = [_widget(metric="open"), _widget(metric="overdue", dimension="service")]

    layout = await use_case.execute(_context(), widgets)

    assert layout.is_default is False
    assert layout.widgets == widgets
    assert repository.saved is not None
    assert repository.saved[0] == USER_ID
    assert repository.saved[1] == ORG_ID
    assert [widget["metric"] for widget in repository.saved[2]] == ["open", "overdue"]


@pytest.mark.asyncio
async def test_get_layout_returns_the_default_when_nothing_is_stored() -> None:
    use_case = GetDashboardLayout(FakeLayoutRepository())

    layout = await use_case.execute(_context())

    assert layout.is_default is True
    assert [widget.metric for widget in layout.widgets] == [
        "open",
        "overdue",
        "pending_follow_up",
        "acceptance",
        "open",
        "open",
    ]
    assert [widget.dimension for widget in layout.widgets[4:]] == ["status", "service"]


@pytest.mark.asyncio
async def test_get_layout_falls_back_to_the_default_when_the_layout_is_invalid() -> None:
    repository = FakeLayoutRepository({"layout": [{"metric": "invented"}]})
    use_case = GetDashboardLayout(repository)

    layout = await use_case.execute(_context())

    assert layout.is_default is True
    assert len(layout.widgets) == 6


@pytest.mark.asyncio
async def test_get_layout_returns_the_stored_layout() -> None:
    repository = FakeLayoutRepository(
        {"layout": [{"metric": "overdue", "dimension": "service", "scope": "mine"}]}
    )
    use_case = GetDashboardLayout(repository)

    layout = await use_case.execute(_context())

    assert layout.is_default is False
    assert layout.widgets[0].metric == "overdue"
    assert layout.widgets[0].dimension == "service"
    assert layout.widgets[0].scope == "mine"


@pytest.mark.asyncio
async def test_reset_layout_stores_the_default() -> None:
    repository = FakeLayoutRepository()
    use_case = ResetDashboardLayout(repository)

    layout = await use_case.execute(_context())

    assert layout.is_default is True
    assert repository.saved is not None
    assert [widget["metric"] for widget in repository.saved[2]] == [
        "open",
        "overdue",
        "pending_follow_up",
        "acceptance",
        "open",
        "open",
    ]
