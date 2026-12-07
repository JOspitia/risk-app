"""Persistence port for managing the risk lifecycle."""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID


class RiskRepository(Protocol):
    async def list_risks(
        self, filters: dict[str, str], page: int, size: int
    ) -> tuple[list[dict[str, Any]], int]: ...

    async def list_all(self, filters: dict[str, str]) -> list[dict[str, Any]]: ...

    async def get(self, risk_id: UUID) -> dict[str, Any] | None: ...

    async def update_pentest(
        self, document_id: UUID, changes: dict[str, Any]
    ) -> dict[str, Any] | None: ...

    async def get_history(self, risk_id: UUID) -> list[dict[str, Any]]: ...

    async def follow_ups_since(
        self, risk_ids: list[UUID], since: str
    ) -> dict[UUID, list[dict[str, Any]]]: ...

    async def update(
        self, risk_id: UUID, changes: dict[str, Any], actor_id: UUID
    ) -> dict[str, Any]: ...

    async def record_follow_up(
        self, risk_id: UUID, note: str, actor_id: UUID
    ) -> dict[str, Any]: ...

    async def record_pentest_follow_up(
        self,
        document_id: UUID,
        risk_ids: list[UUID],
        note: str,
        recipients: list[str],
    ) -> UUID: ...

    async def get_pentest_follow_up_data(
        self, document_id: UUID, risk_ids: list[UUID]
    ) -> dict[str, Any]: ...

    async def update_follow_up_email_status(self, follow_up_id: UUID, status: str) -> None: ...

    async def list_pentest_follow_ups(self, document_id: UUID | None) -> list[dict[str, Any]]: ...

    async def register_risk_response(
        self, risk_id: UUID, path: str, name: str, size: int
    ) -> UUID: ...

    async def list_risk_responses(self, risk_id: UUID) -> list[dict[str, Any]]: ...

    async def list_pentest_responses(self, document_id: UUID) -> list[dict[str, Any]]: ...

    async def register_pentest_response_file(
        self, document_id: UUID, path: str, name: str, size: int
    ) -> UUID: ...

    async def list_pentest_response_files(self, document_id: UUID) -> list[dict[str, Any]]: ...

    async def list_response_file_paths(self, document_id: UUID) -> list[str]: ...


class RiskMetricsRepository(Protocol):
    """Port for the aggregate counts of the metrics workspace (ADR-88).

    The count happens in the database: the adapter receives the aggregate, not
    the rows it aggregates.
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
    ) -> dict[str, Any]: ...


class DashboardLayoutRepository(Protocol):
    """Port for the layout of the metrics workspace of each user (ADR-88)."""

    async def get_layout(self, user_id: UUID) -> dict[str, Any] | None: ...

    async def save_layout(
        self, user_id: UUID, organization_id: UUID, layout: list[dict[str, Any]]
    ) -> None: ...
