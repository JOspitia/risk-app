"""Puertos de persistencia de documentos y almacenamiento privado."""

from __future__ import annotations

from typing import Protocol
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
