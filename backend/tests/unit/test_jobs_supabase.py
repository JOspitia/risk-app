"""Pentest metadata is included in the job DTO."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.adapters.supabase.jobs import SupabaseJobRepository


class FakeDataClient:
    def __init__(self) -> None:
        self.queries: list[tuple[str, str, dict[str, str]]] = []

    async def seleccionar(
        self,
        table: str,
        columns: str,
        filters: dict[str, str],
        orden: str | None = None,
        limit: int | None = None,
        timeout: float | None = None,
    ) -> list[dict[str, Any]]:
        self.queries.append((table, columns, filters))
        if table == "jobs":
            if "status" in filters:
                return []
            return [
                {
                    "id": "11111111-1111-4111-8111-111111111111",
                    "document_id": "22222222-2222-4222-8222-222222222222",
                    "user_id": "33333333-3333-4333-8333-333333333333",
                    "status": "completed",
                    "progress": 100,
                    "created_at": "2026-11-29T10:00:00Z",
                }
            ]
        return [
            {
                "id": "22222222-2222-4222-8222-222222222222",
                "file_name": "pentest.pdf",
                "service": "Cloud platform",
                "service_version": "2.4",
                "evaluation_name": "Quarterly pentest",
                "default_owner_name": "Security team",
                "report_date": "2026-11-28",
                "due_date": None,
            }
        ]


@pytest.mark.asyncio
async def test_list_jobs_includes_pentest_metadata_without_per_row_queries() -> None:
    client = FakeDataClient()
    repository = SupabaseJobRepository(client)  # type: ignore[arg-type]

    jobs = await repository.list_jobs(UUID("33333333-3333-4333-8333-333333333333"), 20)

    assert jobs[0]["evaluation_name"] == "Quarterly pentest"
    assert jobs[0]["service"] == "Cloud platform"
    assert jobs[0]["default_owner_name"] == "Security team"
    assert jobs[0]["report_date"] == "2026-11-28"
    assert client.queries[-1][0] == "documents"
    assert client.queries[-1][2]["id"].startswith("in.(")
