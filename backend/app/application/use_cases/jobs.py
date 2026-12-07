"""Use cases for the job tracking lifecycle.

Every use case returns a **DTO** (`JobDTO`), never the row read from the
repository (Gate 4). The mapping lives in `app.application.dto.jobs`, so the
columns that exist for the database alone (`user_id`, `type`,
`last_heartbeat_at`) cannot reach a response.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.application.audit.context import AuditContext
from app.application.dto.jobs import JobDTO, job_to_dto
from app.domain.errors import NotFoundError
from app.domain.ports.jobs import JobRepository

ANALYZE_PERMISSION = "documents.analyze"


@dataclass(frozen=True)
class OpenJob:
    jobs: JobRepository

    async def execute(self, document_id: UUID, ctx: AuditContext) -> JobDTO:
        ctx.require(ANALYZE_PERMISSION)
        if ctx.user_id is None:
            raise NotFoundError("The document does not exist")
        row = await self.jobs.create(document_id, ctx.user_id)
        return job_to_dto(row)


@dataclass(frozen=True)
class GetJob:
    jobs: JobRepository

    async def execute(self, job_id: UUID, ctx: AuditContext) -> JobDTO:
        ctx.require("documents.view")
        row = await self.jobs.get(job_id)
        if row is None:
            raise NotFoundError("The job does not exist")
        if str(row["user_id"]) != str(ctx.user_id):
            raise NotFoundError("The job does not exist")
        return job_to_dto(row)


@dataclass(frozen=True)
class ListJobs:
    jobs: JobRepository

    async def execute(self, ctx: AuditContext, limit: int = 20) -> list[JobDTO]:
        ctx.require("documents.view")
        if ctx.user_id is None:
            return []
        rows = await self.jobs.list_jobs(ctx.user_id, limit)
        return [job_to_dto(row) for row in rows]


@dataclass(frozen=True)
class ReportJob:
    jobs: JobRepository

    async def execute(
        self,
        job_id: UUID,
        report: dict[str, Any],
        ctx: AuditContext,
    ) -> JobDTO:
        ctx.require(ANALYZE_PERMISSION)
        # The RPC locks and checks ownership in the same transaction as the
        # report. A prior read would introduce a race between validation and writing.
        row = await self.jobs.report_progress(job_id, report)
        return job_to_dto(row)
