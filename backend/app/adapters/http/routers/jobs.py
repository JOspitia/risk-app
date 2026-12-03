"""Routes for persisted job tracking."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.adapters.http.deps import (
    audit_context,
    job_use_cases,
    list_jobs_use_case,
    require_profile,
)
from app.adapters.http.responses import ApiResponse
from app.adapters.http.schemas.jobs import (
    JobResource,
    OpenJobRequest,
    ReportJobRequest,
)
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.jobs import (
    GetJob,
    ListJobs,
    OpenJob,
    ReportJob,
)

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


@router.get("", response_model=ApiResponse[list[JobResource]])
async def list_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: ListJobs = Depends(list_jobs_use_case),
) -> ApiResponse[list[JobResource]]:
    """List the user's recent jobs for the progress view."""
    rows = await case.execute(ctx, limit)
    return ApiResponse.ok(
        [JobResource.from_row(row) for row in rows],
        message="Jobs retrieved",
    )


@router.post("", response_model=ApiResponse[JobResource], status_code=status.HTTP_201_CREATED)
async def open_job(
    cmd: OpenJobRequest,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    cases: tuple[OpenJob, GetJob, ReportJob] = Depends(job_use_cases),
) -> ApiResponse[JobResource]:
    row = await cases[0].execute(cmd.document_id, ctx)
    return ApiResponse.ok(JobResource.from_row(row), message="Job started")


@router.get("/{job_id}", response_model=ApiResponse[JobResource])
async def get_job(
    job_id: UUID,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    cases: tuple[OpenJob, GetJob, ReportJob] = Depends(job_use_cases),
) -> ApiResponse[JobResource]:
    row = await cases[1].execute(job_id, ctx)
    return ApiResponse.ok(JobResource.from_row(row), message="Job retrieved")


@router.post("/{job_id}/progress", response_model=ApiResponse[JobResource])
async def report_progress(
    job_id: UUID,
    cmd: ReportJobRequest,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    cases: tuple[OpenJob, GetJob, ReportJob] = Depends(job_use_cases),
) -> ApiResponse[JobResource]:
    row = await cases[2].execute(job_id, cmd.to_dict(), ctx)
    return ApiResponse.ok(JobResource.from_row(row), message="Progress recorded")
