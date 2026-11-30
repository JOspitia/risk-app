"""Puerto de persistencia para la gestion del ciclo de vida de riesgos."""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID


class RiesgoRepository(Protocol):
    async def listar(
        self, filtros: dict[str, str], pagina: int, tamano: int
    ) -> tuple[list[dict[str, Any]], int]: ...

    async def listar_todos(self, filtros: dict[str, str]) -> list[dict[str, Any]]: ...

    async def obtener(self, riesgo_id: UUID) -> dict[str, Any] | None: ...

    async def historial(self, riesgo_id: UUID) -> list[dict[str, Any]]: ...

    async def seguimientos_desde(
        self, riesgo_ids: list[UUID], desde: str
    ) -> dict[UUID, list[dict[str, Any]]]: ...

    async def actualizar(
        self, riesgo_id: UUID, cambios: dict[str, Any], actor_id: UUID
    ) -> dict[str, Any]: ...

    async def registrar_seguimiento(
        self, riesgo_id: UUID, nota: str, actor_id: UUID
    ) -> dict[str, Any]: ...
