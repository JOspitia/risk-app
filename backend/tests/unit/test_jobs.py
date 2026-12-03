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

USUARIO = UUID("11111111-1111-4111-8111-111111111111")
OTRO_USUARIO = UUID("22222222-2222-4222-8222-222222222222")
TRABAJO = UUID("33333333-3333-4333-8333-333333333333")
DOCUMENTO = UUID("44444444-4444-4444-8444-444444444444")


class TrabajosEnMemoria:
    def __init__(self, propietario: UUID = USUARIO) -> None:
        self.propietario = propietario
        self.creations: list[tuple[UUID, UUID]] = []
        self.reports: list[tuple[UUID, dict[str, Any]]] = []
        self.listing: list[dict[str, Any]] = []

    async def create(self, documento_id: UUID, user_id: UUID) -> dict[str, Any]:
        self.creations.append((documento_id, user_id))
        return {"id": str(TRABAJO), "estado": "en_cola", "progreso": 0}

    async def get(self, trabajo_id: UUID) -> dict[str, Any] | None:
        if trabajo_id != TRABAJO:
            return None
        return {"id": str(TRABAJO), "usuario_id": str(self.propietario)}

    async def list_jobs(self, user_id: UUID, limit: int) -> list[dict[str, Any]]:
        return self.listing[:limit]

    async def report_progress(self, trabajo_id: UUID, reporte: dict[str, Any]) -> dict[str, Any]:
        self.reports.append((trabajo_id, reporte))
        return {"id": str(TRABAJO), **reporte}


def contexto(permissions: set[str]) -> AuditContext:
    return AuditContext(
        user_id=USUARIO,
        organization_id=UUID(int=1),
        permissions=Permissions(permissions),
    )


@pytest.mark.asyncio
async def test_open_job_requires_permission_before_persisting() -> None:
    repositorio = TrabajosEnMemoria()
    caso = OpenJob(repositorio)

    with pytest.raises(ForbiddenError):
        await caso.execute(DOCUMENTO, contexto(set()))

    assert repositorio.creaciones == []


@pytest.mark.asyncio
async def test_open_job_associates_authenticated_user() -> None:
    repositorio = TrabajosEnMemoria()
    result = await OpenJob(repositorio).execute(DOCUMENTO, contexto({"documents.analyze"}))

    assert result["estado"] == "en_cola"
    assert repositorio.creaciones == [(DOCUMENTO, USUARIO)]


@pytest.mark.asyncio
async def test_report_job_delegates_atomic_validation_to_repository() -> None:
    repositorio = TrabajosEnMemoria(propietario=OTRO_USUARIO)

    await ReportJob(repositorio).execute(
        TRABAJO, {"progreso": 40}, contexto({"documents.analyze"})
    )

    assert repositorio.reportes == [(TRABAJO, {"progreso": 40})]


@pytest.mark.asyncio
async def test_querying_missing_job_returns_404() -> None:
    with pytest.raises(NotFoundError):
        await GetJob(TrabajosEnMemoria()).execute(
            UUID(int=9), contexto({"documents.view"})
        )


@pytest.mark.asyncio
async def test_list_jobs_requires_read_permission() -> None:
    with pytest.raises(ForbiddenError):
        await ListJobs(TrabajosEnMemoria()).execute(contexto(set()))
