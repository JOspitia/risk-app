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

    async def actualizar_pentest(
        self, documento_id: UUID, cambios: dict[str, Any]
    ) -> dict[str, Any] | None: ...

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

    async def registrar_seguimiento_pentest(
        self,
        documento_id: UUID,
        riesgo_ids: list[UUID],
        nota: str,
        destinatarios: list[str],
    ) -> UUID: ...

    async def datos_seguimiento_pentest(
        self, documento_id: UUID, riesgo_ids: list[UUID]
    ) -> dict[str, Any]: ...

    async def actualizar_estado_correo_seguimiento(
        self, seguimiento_id: UUID, estado: str
    ) -> None: ...

    async def listar_seguimientos_pentest(
        self, documento_id: UUID | None
    ) -> list[dict[str, Any]]: ...

    async def registrar_respuesta_riesgo(
        self, riesgo_id: UUID, ruta: str, nombre: str, tamano: int
    ) -> UUID: ...

    async def listar_respuestas_riesgo(self, riesgo_id: UUID) -> list[dict[str, Any]]: ...

    async def listar_respuestas_pentest(self, documento_id: UUID) -> list[dict[str, Any]]: ...

    async def registrar_archivo_respuesta_pentest(
        self, documento_id: UUID, ruta: str, nombre: str, tamano: int
    ) -> UUID: ...

    async def listar_archivos_respuesta_pentest(
        self, documento_id: UUID
    ) -> list[dict[str, Any]]: ...
