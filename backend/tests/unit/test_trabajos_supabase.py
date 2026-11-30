"""Metadatos del pentest incluidos en el DTO de seguimiento."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.adapters.supabase.trabajos import TrabajoRepositorySupabase


class ClienteDatosFalso:
    def __init__(self) -> None:
        self.consultas: list[tuple[str, str, dict[str, str]]] = []

    async def seleccionar(
        self,
        tabla: str,
        columnas: str,
        filtros: dict[str, str],
        orden: str | None = None,
        limite: int | None = None,
        timeout: float | None = None,
    ) -> list[dict[str, Any]]:
        self.consultas.append((tabla, columnas, filtros))
        if tabla == "trabajos":
            if "estado" in filtros:
                return []
            return [
                {
                    "id": "11111111-1111-4111-8111-111111111111",
                    "documento_id": "22222222-2222-4222-8222-222222222222",
                    "usuario_id": "33333333-3333-4333-8333-333333333333",
                    "estado": "completado",
                    "progreso": 100,
                    "creado_en": "2026-11-29T10:00:00Z",
                }
            ]
        return [
            {
                "id": "22222222-2222-4222-8222-222222222222",
                "nombre_archivo": "pentest.pdf",
                "servicio": "Cloud platform",
                "version_servicio": "2.4",
                "nombre_evaluacion": "Quarterly pentest",
                "owner_defecto_nombre": "Security team",
                "fecha_reporte": "2026-11-28",
                "fecha_vencimiento": None,
            }
        ]


@pytest.mark.asyncio
async def test_listar_trabajos_incluye_metadatos_del_pentest_sin_consulta_por_fila() -> None:
    cliente = ClienteDatosFalso()
    repositorio = TrabajoRepositorySupabase(cliente)  # type: ignore[arg-type]

    trabajos = await repositorio.listar(UUID("33333333-3333-4333-8333-333333333333"), 20)

    assert trabajos[0]["nombre_evaluacion"] == "Quarterly pentest"
    assert trabajos[0]["servicio"] == "Cloud platform"
    assert trabajos[0]["owner_defecto_nombre"] == "Security team"
    assert trabajos[0]["fecha_reporte"] == "2026-11-28"
    assert cliente.consultas[-1][0] == "documentos"
    assert cliente.consultas[-1][2]["id"].startswith("in.(")
