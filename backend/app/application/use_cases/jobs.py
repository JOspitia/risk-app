"""Use cases for the job tracking lifecycle."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.application.audit.context import AuditContext
from app.domain.errors import NotFoundError
from app.domain.ports.jobs import JobRepository

ANALYZE_PERMISSION = "documents.analyze"


@dataclass(frozen=True)
class OpenJob:
    jobs: JobRepository

    async def execute(self, document_id: UUID, ctx: AuditContext) -> dict[str, Any]:
        ctx.require(ANALYZE_PERMISSION)
        if ctx.user_id is None:
            raise NotFoundError("The document does not exist")
        return await self.jobs.create(document_id, ctx.user_id)


@dataclass(frozen=True)
class GetJob:
    jobs: JobRepository

    async def execute(self, job_id: UUID, ctx: AuditContext) -> dict[str, Any]:
        ctx.require("documents.view")
        job = await self.jobs.get(job_id)
        if job is None:
            raise NotFoundError("The job does not exist")
        if str(job["user_id"]) != str(ctx.user_id):
            raise NotFoundError("The job does not exist")
        return job


@dataclass(frozen=True)
class ListJobs:
    jobs: JobRepository

    async def execute(self, ctx: AuditContext, limit: int = 20) -> list[dict[str, Any]]:
        ctx.require("documents.view")
        if ctx.user_id is None:
            return []
        return await self.jobs.list_jobs(ctx.user_id, limit)


@dataclass(frozen=True)
class ReportJob:
    jobs: JobRepository

    async def execute(
        self, job_id: UUID, report: dict[str, Any], ctx: AuditContext
    ) -> dict[str, Any]:
        ctx.require(ANALYZE_PERMISSION)
        # The RPC locks and checks ownership in the same transaction as the
        # report. A prior read would introduce a race between validation and writing.
        return await self.jobs.report_progress(job_id, report)


@dataclass(frozen=True)
class JobCreatedDTO:
    job_id: UUID
    status: str
    progress: int
