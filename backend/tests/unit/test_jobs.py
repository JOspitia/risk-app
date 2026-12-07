"""Authorization and ownership rules for jobs."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.application.audit.context import AuditContext
from app.application.use_cases.jobs import (
    GetJob,
    ListJobs,
    OpenJob,
    ReportJob,
)
from app.domain.errors import ForbiddenError, NotFoundError
from app.domain.services.permissions import Permissions

USER = UUID("11111111-1111-4111-8111-111111111111")
OTHER_USER = UUID("22222222-2222-4222-8222-222222222222")
JOB = UUID("33333333-3333-4333-8333-333333333333")
DOCUMENT = UUID("44444444-4444-4444-8444-444444444444")


class InMemoryJobs:
    def __init__(self, owner: UUID = USER) -> None:
        self.owner = owner
        self.creations: list[tuple[UUID, UUID]] = []
        self.reports: list[tuple[UUID, dict[str, Any]]] = []
        self.listing: list[dict[str, Any]] = []

    async def create(self, document_id: UUID, user_id: UUID) -> dict[str, Any]:
        self.creations.append((document_id, user_id))
        return {
            "id": str(JOB),
            "document_id": str(document_id),
            "user_id": str(user_id),
            "status": "queued",
            "progress": 0,
            "current_step": None,
            "mode": "browser_local",
            "created_at": "2026-12-06T10:00:00+00:00",
        }

    async def get(self, job_id: UUID) -> dict[str, Any] | None:
        if job_id != JOB:
            return None
        return {
            "id": str(JOB),
            "document_id": str(DOCUMENT),
            "user_id": str(self.owner),
            "status": "queued",
            "progress": 0,
            "current_step": None,
            "mode": "browser_local",
            "created_at": "2026-12-06T10:00:00+00:00",
        }

    async def list_jobs(self, user_id: UUID, limit: int) -> list[dict[str, Any]]:
        return self.listing[:limit]

    async def report_progress(self, job_id: UUID, report: dict[str, Any]) -> dict[str, Any]:
        self.reports.append((job_id, report))
        return {
            "id": str(JOB),
            "document_id": str(DOCUMENT),
            "user_id": str(self.owner),
            "status": "queued",
            "progress": 0,
            "current_step": None,
            "mode": "browser_local",
            "created_at": "2026-12-06T10:00:00+00:00",
            **report,
        }


def context(permissions: set[str]) -> AuditContext:
    return AuditContext(
        user_id=USER,
        organization_id=UUID(int=1),
        permissions=Permissions(permissions),
    )


@pytest.mark.asyncio
async def test_open_job_requires_permission_before_persisting() -> None:
    repository = InMemoryJobs()
    use_case = OpenJob(repository)

    with pytest.raises(ForbiddenError):
        await use_case.execute(DOCUMENT, context(set()))

    assert repository.creations == []


@pytest.mark.asyncio
async def test_open_job_associates_authenticated_user() -> None:
    repository = InMemoryJobs()
    result = await OpenJob(repository).execute(DOCUMENT, context({"documents.analyze"}))

    assert result.status == "queued"
    assert repository.creations == [(DOCUMENT, USER)]


@pytest.mark.asyncio
async def test_report_job_delegates_atomic_validation_to_repository() -> None:
    repository = InMemoryJobs(owner=OTHER_USER)

    await ReportJob(repository).execute(JOB, {"progress": 40}, context({"documents.analyze"}))

    assert repository.reports == [(JOB, {"progress": 40})]


@pytest.mark.asyncio
async def test_querying_missing_job_returns_404() -> None:
    with pytest.raises(NotFoundError):
        await GetJob(InMemoryJobs()).execute(UUID(int=9), context({"documents.view"}))


@pytest.mark.asyncio
async def test_list_jobs_requires_read_permission() -> None:
    with pytest.raises(ForbiddenError):
        await ListJobs(InMemoryJobs()).execute(context(set()))
