"""Persistence ports of the report template (ADR-90)."""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID


class ReportMetricsRepository(Protocol):
    """Port for the aggregate and the underlying data of the report widgets.

    Both happen in the database: the adapter receives the counts and the
    bounded rows, never the rows it counts.
    """

    async def count_metrics(
        self,
        *,
        metric: str,
        dimension: str,
        scope: str,
        period_days: int,
        threshold_days: int,
        service: str | None,
        filters: dict[str, list[str]],
    ) -> dict[str, Any]: ...

    async def metric_rows(
        self,
        *,
        metric: str,
        scope: str,
        period_days: int,
        threshold_days: int,
        service: str | None,
        filters: dict[str, list[str]],
        dimension: str,
        bucket: str | None,
        limit: int,
    ) -> list[dict[str, Any]]: ...


class DashboardLayoutRepository(Protocol):
    """Port for the layout of the report template of each user."""

    async def get_layout(self, user_id: UUID) -> dict[str, Any] | None: ...

    async def save_layout(
        self, user_id: UUID, organization_id: UUID, layout: list[dict[str, Any]]
    ) -> None: ...
