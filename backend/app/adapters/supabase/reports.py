"""PostgREST adapter for the report template (ADR-90)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.adapters.supabase.client import DataClient
from app.domain.ports.reports import DashboardLayoutRepository, ReportMetricsRepository


class ReportMetricsRepositorySupabase(ReportMetricsRepository):
    """Counts and rows with the database functions (ADR-90).

    The aggregate never leaves the database: the function returns the buckets
    and the total, not the rows it counted. The rows behind a number are
    requested separately, and they are bounded by the function.
    """

    def __init__(self, client: DataClient) -> None:
        self._client = client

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
    ) -> dict[str, Any]:
        payload = await self._client.call_rpc(
            "risk_metrics",
            {
                "p_metric": metric,
                "p_dimension": dimension,
                "p_scope": scope,
                "p_period_days": period_days,
                "p_threshold_days": threshold_days,
                "p_service": service,
                "p_filters": filters,
            },
        )
        return payload if isinstance(payload, dict) else {}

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
    ) -> list[dict[str, Any]]:
        payload = await self._client.call_rpc(
            "risk_metric_rows",
            {
                "p_metric": metric,
                "p_scope": scope,
                "p_period_days": period_days,
                "p_threshold_days": threshold_days,
                "p_service": service,
                "p_filters": filters,
                "p_limit": limit,
                "p_dimension": dimension,
                "p_bucket": bucket,
            },
        )
        if not isinstance(payload, list):
            return []
        return [row for row in payload if isinstance(row, dict)]


class DashboardLayoutRepositorySupabase(DashboardLayoutRepository):
    """The layout of each user, isolated by the row level security (ADR-88)."""

    def __init__(self, client: DataClient) -> None:
        self._client = client

    async def get_layout(self, user_id: UUID) -> dict[str, Any] | None:
        rows = await self._client.select(
            "dashboard_layouts",
            "layout,updated_at",
            {"user_id": f"eq.{user_id}", "name": "eq.default"},
            limit=1,
        )
        return rows[0] if rows else None

    async def save_layout(
        self, user_id: UUID, organization_id: UUID, layout: list[dict[str, Any]]
    ) -> None:
        changes = {
            "layout": layout,
            "organization_id": str(organization_id),
            "updated_at": datetime.now(UTC).isoformat(),
        }
        affected = await self._client.update(
            "dashboard_layouts",
            {"user_id": f"eq.{user_id}", "name": "eq.default"},
            changes,
        )
        if affected == 0:
            await self._client.insert(
                "dashboard_layouts",
                {
                    "user_id": str(user_id),
                    "organization_id": str(organization_id),
                    "name": "default",
                    "layout": layout,
                },
            )
