"""Store scoped, typed preference rows via the authenticated Data API."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.adapters.supabase.client import DataClient
from app.domain.ports.saved_risk_views import (
    RiskViewFilters,
    SavedRiskView,
    SavedRiskViewScope,
)

TABLE = "saved_risk_views"
COLUMNS = "id,name,report_search,finding_search,finding_status"


def _scope_filters(scope: SavedRiskViewScope) -> dict[str, str]:
    return {"user_id": f"eq.{scope.user_id}", "organization_id": f"eq.{scope.organization_id}"}


def _values(view: SavedRiskView) -> dict[str, str | None]:
    return {
        "name": view.name,
        "report_search": view.filters.report_search,
        "finding_search": view.filters.finding_search,
        "finding_status": view.filters.finding_status,
    }


def _view(row: dict[str, Any]) -> SavedRiskView:
    return SavedRiskView(
        id=UUID(row["id"]),
        name=row["name"],
        filters=RiskViewFilters(row["report_search"], row["finding_search"], row["finding_status"]),
    )


class SupabaseSavedRiskViewRepository:
    def __init__(self, client: DataClient) -> None:
        self._client = client

    async def list(
        self, scope: SavedRiskViewScope, page: int, size: int
    ) -> tuple[list[SavedRiskView], int]:
        rows, total = await self._client.select_paginated(
            TABLE, COLUMNS, _scope_filters(scope), order="name.asc,id.asc", page=page, size=size
        )
        return [_view(row) for row in rows], total

    async def create(self, scope: SavedRiskViewScope, view: SavedRiskView) -> None:
        await self._client.insert(
            TABLE,
            {
                "id": str(view.id),
                "user_id": str(scope.user_id),
                "organization_id": str(scope.organization_id),
                **_values(view),
            },
        )

    async def update(self, scope: SavedRiskViewScope, view: SavedRiskView) -> bool:
        affected = await self._client.update(
            TABLE, {**_scope_filters(scope), "id": f"eq.{view.id}"}, _values(view)
        )
        return affected == 1
