"""The job use cases return DTOs, never the raw row (Gate 4).

The repository is a fake: the test pins the **boundary**, not the query. The
row returned by the adapter is a storage detail; the use case maps it to the
DTO the application layer publishes.
"""

from __future__ import annotations

from dataclasses import fields
from typing import Any
from uuid import UUID

import pytest

from app.application.audit.context import AuditContext
from app.application.dto.jobs import JobDTO
from app.application.use_cases.jobs import (
    GetJob,
    ListJobs,
    OpenJob,
    ReportJob,
)
from app.domain.services.permissions import Permissions

USER = UUID("11111111-1111-4111-8111-111111111111")
OTHER_USER = UUID("22222222-2222-4222-8222-222222222222")
JOB = UUID("33333333-3333-4333-8333-333333333333")
DOCUMENT = UUID("44444444-4444-4444-8444-444444444444")

# Columns the database keeps for itself. None of them is published.
STORAGE_ONLY_COLUMNS = ("user_id", "type", "last_heartbeat_at", "deleted_at")


def _row(**changes: Any) -> dict[str, Any]:
    """Build a job row as the adapter returns it."""
    row: dict[str, Any] = {
        "id": str(JOB),
        "document_id": str(DOCUMENT),
        "user_id": str(USER),
        "type": "analysis",
        "status": "queued",
        "progress": 0,
        "current_step": None,
        "mode": "browser_local",
        "started_at": None,
        "finished_at": None,
        "duration_ms": None,
        "last_heartbeat_at": "2026-12-06T10:00:00+00:00",
        "error_message": None,
        "created_at": "2026-12-06T10:00:00+00:00",
        "activities": [],
        "retry_count": 0,
    }
    row.update(changes)
    return row


class InMemoryJobs:
    def __init__(self, owner: UUID = USER) -> None:
        self.owner = owner
        self.row = _row(user_id=str(owner))
        self.listing = [self.row]

    async def create(self, document_id: UUID, user_id: UUID) -> dict[str, Any]:
        return {**self.row, "document_id": str(document_id)}

    async def get(self, job_id: UUID) -> dict[str, Any] | None:
        if job_id != JOB:
            return None
        return self.row

    async def list_jobs(self, user_id: UUID, limit: int) -> list[dict[str, Any]]:
        return self.listing[:limit]

    async def report_progress(self, job_id: UUID, report: dict[str, Any]) -> dict[str, Any]:
        return {**self.row, **report}


def context(permissions: set[str]) -> AuditContext:
    return AuditContext(
        user_id=USER,
        organization_id=UUID(int=1),
        permissions=Permissions(permissions),
    )


@pytest.mark.asyncio
async def test_open_job_returns_a_dto_instead_of_the_row() -> None:
    result = await OpenJob(InMemoryJobs()).execute(DOCUMENT, context({"documents.analyze"}))

    assert isinstance(result, JobDTO)
    assert not isinstance(result, dict)
    assert result.id == JOB
    assert result.document_id == DOCUMENT
    assert result.status == "queued"
    assert result.progress == 0
    assert result.mode == "browser_local"


@pytest.mark.asyncio
async def test_get_job_returns_a_dto_instead_of_the_row() -> None:
    result = await GetJob(InMemoryJobs()).execute(JOB, context({"documents.view"}))

    assert isinstance(result, JobDTO)
    assert result.id == JOB
    assert result.created_at.year == 2026


@pytest.mark.asyncio
async def test_list_jobs_returns_a_list_of_dtos() -> None:
    results = await ListJobs(InMemoryJobs()).execute(context({"documents.view"}))

    assert len(results) == 1
    assert all(isinstance(result, JobDTO) for result in results)


@pytest.mark.asyncio
async def test_report_job_returns_a_dto_instead_of_the_row() -> None:
    result = await ReportJob(InMemoryJobs()).execute(
        JOB,
        {"progress": 40},
        context({"documents.analyze"}),
    )

    assert isinstance(result, JobDTO)
    assert result.progress == 40


@pytest.mark.asyncio
async def test_the_dto_does_not_expose_the_columns_the_database_keeps() -> None:
    result = await GetJob(InMemoryJobs()).execute(JOB, context({"documents.view"}))

    published = {field.name for field in fields(result)}
    for column in STORAGE_ONLY_COLUMNS:
        assert column not in published


@pytest.mark.asyncio
async def test_the_dto_keeps_the_activity_list_without_the_raw_rows() -> None:
    repository = InMemoryJobs()
    repository.row = _row(
        activities=[
            {
                "report_id": "report-1",
                "type": "chunk",
                "message": "Block 1 of 1 completed.",
                "start_page": 1,
                "end_page": 1,
                "duration_ms": 120,
                "created_at": "2026-12-06T10:01:00+00:00",
            }
        ]
    )

    result = await GetJob(repository).execute(JOB, context({"documents.view"}))

    assert len(result.activities) == 1
    assert result.activities[0].report_id == "report-1"
    assert result.activities[0].message == "Block 1 of 1 completed."
