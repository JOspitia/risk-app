"""Adaptador de salida de las membresias.

Las consultas viajan con el **JWT del usuario**, no con la llave de servicio:
por eso RLS filtra las filas y el adaptador no decide que se puede ver. El
adaptador mapea filas; la politica vive en la base de datos.

La membresia es la que resuelve el aislamiento (ADR-33): el rol efectivo de
un usuario sale de aqui, no de `perfiles`.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from app.adapters.supabase.cliente import ClienteDatos
from app.adapters.supabase.columnas import COLUMNAS_MEMBRESIA
from app.domain.entities.perfil import Membresia

TABLA_MEMBRESIAS = "organizaciones_miembros"


class MembresiaRepositorySupabase:
    """Implementa el puerto de membresias sobre PostgREST."""

    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

    async def registrar(self, organizacion_id: UUID, usuario_id: UUID, rol: str) -> None:
        await self._cliente.insertar(
            TABLA_MEMBRESIAS,
            {
                "organizacion_id": str(organizacion_id),
                "usuario_id": str(usuario_id),
                "rol": rol,
            },
        )

    async def cambiar_rol(
        self,
        organizacion_id: UUID,
        usuario_id: UUID,
        rol: str,
    ) -> None:
        """Cambia el rol del usuario en esa organizacion.

        Los dos filtros viajan como parametros: la peticion solo toca la fila
        de esa membresia, y RLS decide si la organizacion es la del actor.
        """
        await self._cliente.actualizar(
            TABLA_MEMBRESIAS,
            {
                "organizacion_id": f"eq.{organizacion_id}",
                "usuario_id": f"eq.{usuario_id}",
            },
            {"rol": rol},
        )

    async def buscar(
        self,
        organizacion_id: UUID,
        usuario_id: UUID,
    ) -> Membresia | None:
        filas = await self._cliente.seleccionar(
            TABLA_MEMBRESIAS,
            COLUMNAS_MEMBRESIA,
            {
                "organizacion_id": f"eq.{organizacion_id}",
                "usuario_id": f"eq.{usuario_id}",
            },
            limite=1,
        )
        if not filas:
            return None
        return _mapear_membresia(filas[0])

    async def listar(self, organizacion_id: UUID) -> Sequence[Membresia]:
        filas = await self._cliente.seleccionar(
            TABLA_MEMBRESIAS,
            COLUMNAS_MEMBRESIA,
            {"organizacion_id": f"eq.{organizacion_id}"},
            orden="usuario_id.asc",
        )
        return [_mapear_membresia(fila) for fila in filas]


def _mapear_membresia(fila: dict[str, Any]) -> Membresia:
    """Fila de `organizaciones_miembros` a entidad de dominio."""
    return Membresia(
        organizacion_id=UUID(str(fila["organizacion_id"])),
        usuario_id=UUID(str(fila["usuario_id"])),
        rol=str(fila["rol"]),
    )
