"""Casos de uso del ciclo de vida del seguimiento de análisis."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.application.audit.contexto import AuditContext
from app.domain.errors import NoEncontradoError
from app.domain.ports.trabajos import TrabajoRepository

PERMISO_ANALIZAR = "documentos.analizar"


@dataclass(frozen=True)
class AbrirTrabajo:
    trabajos: TrabajoRepository

    async def ejecutar(self, documento_id: UUID, ctx: AuditContext) -> dict[str, Any]:
        ctx.exige(PERMISO_ANALIZAR)
        if ctx.usuario_id is None:
            raise NoEncontradoError("The document does not exist")
        return await self.trabajos.crear(documento_id, ctx.usuario_id)


@dataclass(frozen=True)
class ConsultarTrabajo:
    trabajos: TrabajoRepository

    async def ejecutar(self, trabajo_id: UUID, ctx: AuditContext) -> dict[str, Any]:
        ctx.exige("documentos.ver")
        trabajo = await self.trabajos.obtener(trabajo_id)
        if trabajo is None:
            raise NoEncontradoError("The job does not exist")
        if str(trabajo["usuario_id"]) != str(ctx.usuario_id):
            raise NoEncontradoError("The job does not exist")
        return trabajo


@dataclass(frozen=True)
class ListarTrabajos:
    trabajos: TrabajoRepository

    async def ejecutar(self, ctx: AuditContext, limite: int = 20) -> list[dict[str, Any]]:
        ctx.exige("documentos.ver")
        if ctx.usuario_id is None:
            return []
        return await self.trabajos.listar(ctx.usuario_id, limite)


@dataclass(frozen=True)
class ReportarTrabajo:
    trabajos: TrabajoRepository

    async def ejecutar(
        self, trabajo_id: UUID, reporte: dict[str, Any], ctx: AuditContext
    ) -> dict[str, Any]:
        ctx.exige(PERMISO_ANALIZAR)
        # La RPC bloquea y comprueba la propiedad en la misma transacción del
        # reporte. Una lectura previa introduciría una carrera entre validar y escribir.
        return await self.trabajos.reportar(trabajo_id, reporte)


@dataclass(frozen=True)
class TrabajoCreadoDTO:
    trabajo_id: UUID
    estado: str
    progreso: int
