"""Puertos de persistencia de documentos y almacenamiento privado."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

from app.domain.entities.documento import Documento


class DocumentoRepository(Protocol):
    """Lectura y escritura de los metadatos del documento."""

    async def buscar_duplicado(self, usuario_id: UUID, hash_sha256: str) -> UUID | None: ...

    async def crear(self, documento: Documento) -> None: ...

    async def obtener(self, usuario_id: UUID, documento_id: UUID) -> Documento | None: ...

    async def confirmar_archivo(
        self,
        usuario_id: UUID,
        documento_id: UUID,
        ruta: str,
        tamano_bytes: int,
        tipo_mime: str,
    ) -> None: ...


class ArchivoPrivado(Protocol):
    """Operaciones del almacenamiento hechas con el JWT del usuario."""

    async def metadatos(self, ruta: str) -> tuple[int, str]: ...

    async def url_descarga(self, ruta: str, expira_en: int) -> str: ...


@dataclass(frozen=True)
class AnalisisAPersistir:
    """El resultado del analisis, en la forma que se persiste.

    Los tres ultimos campos son los que viajan a `bloques` y a
    `analisis_documentos`: `bloques` es la lista de bloques con su rango y
    sus datos estructurados, `resumenes` es un resumen por bloque y
    `riesgos` es la lista consolidada del analisis.
    """

    documento_id: UUID
    plantilla_id: UUID
    plantilla_version: int
    modelo: str
    total_bloques: int
    resumen_ejecutivo: str
    riesgos: list[dict[str, Any]]
    resumenes: list[dict[str, Any]]
    bloques: list[dict[str, Any]]


class AnalisisRepository(Protocol):
    """La persistencia del resultado, en **una sola transaccion**.

    Documento, bloques, analisis e historial se escriben juntos: no puede
    quedar un documento sin bloques ni un analisis sin documento (CA-08).
    """

    async def guardar(self, analisis: AnalisisAPersistir) -> UUID: ...
