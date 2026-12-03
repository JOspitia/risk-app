"""Routes for persisted job tracking."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.adapters.http.deps import (
    contexto_auditoria,
    job_use_cases,
    list_jobs_use_case,
    requiere_perfil,
)
from app.adapters.http.responses import Respuesta
from app.adapters.http.schemas.jobs import (
    AbrirTrabajoRequest,
    ReportarTrabajoRequest,
    TrabajoResource,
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


@router.get("", response_model=Respuesta[list[TrabajoResource]])
async def listar_trabajos(
    limit: int = Query(default=20, ge=1, le=100),
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListJobs = Depends(list_jobs_use_case),
) -> Respuesta[list[TrabajoResource]]:
    """List the user's recent jobs for the progress view."""
    rows = await caso.execute(ctx, limit)
    return Respuesta.ok(
        [TrabajoResource.from_row(row) for row in rows],
        message="Jobs retrieved",
    )


@router.post("", response_model=Respuesta[TrabajoResource], status_code=status.HTTP_201_CREATED)
async def abrir_trabajo(
    cmd: AbrirTrabajoRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    casos: tuple[OpenJob, GetJob, ReportJob] = Depends(job_use_cases),
) -> Respuesta[TrabajoResource]:
    row = await casos[0].execute(cmd.document_id, ctx)
    return Respuesta.ok(TrabajoResource.from_row(row), message="Job started")


@router.get("/{job_id}", response_model=Respuesta[TrabajoResource])
async def consultar_trabajo(
    job_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    casos: tuple[OpenJob, GetJob, ReportJob] = Depends(job_use_cases),
) -> Respuesta[TrabajoResource]:
    row = await casos[1].execute(job_id, ctx)
    return Respuesta.ok(TrabajoResource.from_row(row), message="Job retrieved")


@router.post("/{job_id}/progress", response_model=Respuesta[TrabajoResource])
async def reportar_progreso(
    job_id: UUID,
    cmd: ReportarTrabajoRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    casos: tuple[OpenJob, GetJob, ReportJob] = Depends(job_use_cases),
) -> Respuesta[TrabajoResource]:
    row = await casos[2].execute(job_id, cmd.a_dict(), ctx)
    return Respuesta.ok(TrabajoResource.from_row(row), message="Progress recorded")
