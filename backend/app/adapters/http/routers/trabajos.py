"""Rutas del seguimiento persistido de análisis."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.adapters.http.deps import (
    caso_listar_trabajos,
    caso_trabajos,
    contexto_auditoria,
    requiere_perfil,
)
from app.adapters.http.responses import Respuesta
from app.adapters.http.schemas.trabajos import (
    AbrirTrabajoRequest,
    ReportarTrabajoRequest,
    TrabajoResource,
)
from app.application.audit.contexto import AuditContext
from app.application.dto.perfil import PerfilDTO
from app.application.use_cases.trabajos import (
    AbrirTrabajo,
    ConsultarTrabajo,
    ListarTrabajos,
    ReportarTrabajo,
)

router = APIRouter(prefix="/api/v1/trabajos", tags=["trabajos"])


@router.get("", response_model=Respuesta[list[TrabajoResource]])
async def listar_trabajos(
    limite: int = Query(default=20, ge=1, le=100),
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarTrabajos = Depends(caso_listar_trabajos),
) -> Respuesta[list[TrabajoResource]]:
    """Lista los trabajos recientes del usuario para la bandeja de seguimiento."""
    filas = await caso.ejecutar(ctx, limite)
    return Respuesta.ok(
        [TrabajoResource.desde_fila(fila) for fila in filas],
        mensaje="Trabajos consultados",
    )


@router.post("", response_model=Respuesta[TrabajoResource], status_code=status.HTTP_201_CREATED)
async def abrir_trabajo(
    cmd: AbrirTrabajoRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    casos: tuple[AbrirTrabajo, ConsultarTrabajo, ReportarTrabajo] = Depends(caso_trabajos),
) -> Respuesta[TrabajoResource]:
    fila = await casos[0].ejecutar(cmd.documento_id, ctx)
    return Respuesta.ok(TrabajoResource.desde_fila(fila), mensaje="Trabajo abierto")


@router.get("/{trabajo_id}", response_model=Respuesta[TrabajoResource])
async def consultar_trabajo(
    trabajo_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    casos: tuple[AbrirTrabajo, ConsultarTrabajo, ReportarTrabajo] = Depends(caso_trabajos),
) -> Respuesta[TrabajoResource]:
    fila = await casos[1].ejecutar(trabajo_id, ctx)
    return Respuesta.ok(TrabajoResource.desde_fila(fila), mensaje="Trabajo consultado")


@router.post("/{trabajo_id}/progreso", response_model=Respuesta[TrabajoResource])
async def reportar_progreso(
    trabajo_id: UUID,
    cmd: ReportarTrabajoRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    casos: tuple[AbrirTrabajo, ConsultarTrabajo, ReportarTrabajo] = Depends(caso_trabajos),
) -> Respuesta[TrabajoResource]:
    fila = await casos[2].ejecutar(trabajo_id, cmd.a_dict(), ctx)
    return Respuesta.ok(TrabajoResource.desde_fila(fila), mensaje="Progreso registrado")
