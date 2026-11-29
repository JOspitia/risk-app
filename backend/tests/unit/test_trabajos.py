"""Reglas de autorización y propiedad para los trabajos."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.application.audit.contexto import AuditContext
from app.application.use_cases.trabajos import (
    AbrirTrabajo,
    ConsultarTrabajo,
    ListarTrabajos,
    ReportarTrabajo,
)
from app.domain.errors import NoEncontradoError, ProhibidoError
from app.domain.services.permisos import Permisos

USUARIO = UUID("11111111-1111-4111-8111-111111111111")
OTRO_USUARIO = UUID("22222222-2222-4222-8222-222222222222")
TRABAJO = UUID("33333333-3333-4333-8333-333333333333")
DOCUMENTO = UUID("44444444-4444-4444-8444-444444444444")


class TrabajosEnMemoria:
    def __init__(self, propietario: UUID = USUARIO) -> None:
        self.propietario = propietario
        self.creaciones: list[tuple[UUID, UUID]] = []
        self.reportes: list[tuple[UUID, dict[str, Any]]] = []
        self.listado: list[dict[str, Any]] = []

    async def crear(self, documento_id: UUID, usuario_id: UUID) -> dict[str, Any]:
        self.creaciones.append((documento_id, usuario_id))
        return {"id": str(TRABAJO), "estado": "en_cola", "progreso": 0}

    async def obtener(self, trabajo_id: UUID) -> dict[str, Any] | None:
        if trabajo_id != TRABAJO:
            return None
        return {"id": str(TRABAJO), "usuario_id": str(self.propietario)}

    async def listar(self, usuario_id: UUID, limite: int) -> list[dict[str, Any]]:
        return self.listado[:limite]

    async def reportar(self, trabajo_id: UUID, reporte: dict[str, Any]) -> dict[str, Any]:
        self.reportes.append((trabajo_id, reporte))
        return {"id": str(TRABAJO), **reporte}


def contexto(permisos: set[str]) -> AuditContext:
    return AuditContext(
        usuario_id=USUARIO,
        organizacion_id=UUID(int=1),
        permisos=Permisos(permisos),
    )


@pytest.mark.asyncio
async def test_abrir_trabajo_exige_permiso_antes_de_persistir() -> None:
    repositorio = TrabajosEnMemoria()
    caso = AbrirTrabajo(repositorio)

    with pytest.raises(ProhibidoError):
        await caso.ejecutar(DOCUMENTO, contexto(set()))

    assert repositorio.creaciones == []


@pytest.mark.asyncio
async def test_abrir_trabajo_asocia_al_usuario_autenticado() -> None:
    repositorio = TrabajosEnMemoria()
    resultado = await AbrirTrabajo(repositorio).ejecutar(
        DOCUMENTO, contexto({"documentos.analizar"})
    )

    assert resultado["estado"] == "en_cola"
    assert repositorio.creaciones == [(DOCUMENTO, USUARIO)]


@pytest.mark.asyncio
async def test_reportar_trabajo_delega_validacion_atomica_al_repositorio() -> None:
    repositorio = TrabajosEnMemoria(propietario=OTRO_USUARIO)

    await ReportarTrabajo(repositorio).ejecutar(
        TRABAJO, {"progreso": 40}, contexto({"documentos.analizar"})
    )

    assert repositorio.reportes == [(TRABAJO, {"progreso": 40})]


@pytest.mark.asyncio
async def test_consultar_trabajo_inexistente_responde_404() -> None:
    with pytest.raises(NoEncontradoError):
        await ConsultarTrabajo(TrabajosEnMemoria()).ejecutar(
            UUID(int=9), contexto({"documentos.ver"})
        )


@pytest.mark.asyncio
async def test_listar_trabajos_exige_permiso_de_lectura() -> None:
    with pytest.raises(ProhibidoError):
        await ListarTrabajos(TrabajosEnMemoria()).ejecutar(contexto(set()))
