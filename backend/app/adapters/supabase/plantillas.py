"""Adaptador de salida de las plantillas de extraccion.

La lectura va por PostgREST con el **JWT del usuario**: la politica de RLS
decide que filas son visibles (las de la organizacion del actor y la del
sistema), y no el codigo.

El repositorio mapea filas, no politicas: el permiso se comprueba en el caso
de uso (`SKILL.md` 9.1).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.adapters.supabase.cliente import ClienteDatos
from app.domain.ports.plantillas import PlantillaExtraccion

TABLA_PLANTILLAS = "plantillas_extraccion"
COLUMNAS_PLANTILLA = "id,organizacion_id,nombre,version,instruccion,esquema"


class PlantillaRepositorySupabase:
    """Implementa el puerto de plantillas con RLS de usuario final."""

    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

    async def listar_activas(self) -> list[PlantillaExtraccion]:
        """Las plantillas activas que el actor puede ver.

        El filtro de `organizacion_id` **no** se pone aqui: la politica de
        RLS ya deja pasar las de la organizacion del actor y la del
        sistema, y anadir un filtro en el codigo seria una segunda regla
        distinta de la misma decision.
        """
        filas = await self._cliente.seleccionar(
            TABLA_PLANTILLAS,
            COLUMNAS_PLANTILLA,
            {
                "activa": "eq.true",
                "eliminado_en": "is.null",
            },
            orden="version.desc",
        )
        return [_a_plantilla(fila) for fila in filas]


def _a_plantilla(fila: dict[str, Any]) -> PlantillaExtraccion:
    """La fila de `plantillas_extraccion` al objeto del puerto."""
    organizacion_id = fila.get("organizacion_id")
    esquema = fila.get("esquema")
    return PlantillaExtraccion(
        id=UUID(str(fila["id"])),
        organizacion_id=UUID(str(organizacion_id)) if organizacion_id else None,
        nombre=str(fila.get("nombre") or ""),
        version=int(fila.get("version") or 1),
        instruccion=str(fila.get("instruccion") or ""),
        esquema=dict(esquema) if isinstance(esquema, dict) else {},
    )
