"""Puerto de salida de las membresias de una organizacion.

Lo define el dominio y lo implementa la infraestructura
(`adapters/supabase`). La membresia es la que resuelve el aislamiento
(ADR-33): el rol efectivo de un usuario sale de aqui, no de `perfiles`.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from app.domain.entities.perfil import Membresia


class MembresiaRepository(Protocol):
    """Alta y modificacion de las pertenencias a una organizacion."""

    async def registrar(self, organizacion_id: UUID, usuario_id: UUID, rol: str) -> None:
        """Registra al usuario como miembro de la organizacion, con su rol.

        Sin esta fila el aislamiento no tiene nada que resolver y el usuario
        no ve nada.
        """
        ...

    async def cambiar_rol(
        self,
        organizacion_id: UUID,
        usuario_id: UUID,
        rol: str,
    ) -> None:
        """Cambia el rol del usuario **en esa organizacion**.

        Es el rol efectivo: el que consulta la matriz de permisos (ADR-33).
        """
        ...

    async def buscar(
        self,
        organizacion_id: UUID,
        usuario_id: UUID,
    ) -> Membresia | None:
        """La membresia del usuario en la organizacion, o `None` si no tiene.

        `None` cubre tambien el caso en que RLS la oculta: para el llamador
        es lo mismo, y la respuesta lo decide el caso de uso.
        """
        ...

    async def listar(self, organizacion_id: UUID) -> Sequence[Membresia]:
        """Los miembros de la organizacion, con su rol."""
        ...
