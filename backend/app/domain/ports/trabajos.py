"""Puerto de persistencia para el seguimiento de trabajos."""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID


class TrabajoRepository(Protocol):
    async def crear(self, documento_id: UUID, usuario_id: UUID) -> dict[str, Any]: ...

    async def listar(self, usuario_id: UUID, limite: int) -> list[dict[str, Any]]: ...

    async def obtener(self, trabajo_id: UUID) -> dict[str, Any] | None: ...

    async def reportar(self, trabajo_id: UUID, reporte: dict[str, Any]) -> dict[str, Any]: ...
