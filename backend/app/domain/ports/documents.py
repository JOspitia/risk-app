"""Persistence ports for documents and private storage."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from app.domain.entities.document import Document


class DocumentoRepository(Protocol):
    """Read and write document metadata."""

    async def find_duplicate(self, user_id: UUID, sha256_hash: str) -> UUID | None: ...

    async def create(self, document: Document) -> None: ...

    async def get(self, user_id: UUID, document_id: UUID) -> Document | None: ...

    async def get_visible(self, document_id: UUID) -> Document | None: ...

    async def update_pending_metadata(
        self,
        user_id: UUID,
        document_id: UUID,
        file_name: str,
        sha256: str,
        total_pages: int,
        size_bytes: int,
        mime_type: str,
    ) -> None: ...

    async def has_analysis(self, document_id: UUID) -> bool: ...

    async def list_page(self, criteria: CriterioListado) -> PaginaDocumentos: ...

    async def confirm_file(
        self,
        user_id: UUID,
        document_id: UUID,
        file_path: str,
        size_bytes: int,
        mime_type: str,
    ) -> None: ...

    async def delete(
        self,
        document_id: UUID,
        ip: str | None,
        user_agent: str | None,
    ) -> None: ...


class ArchivoPrivado(Protocol):
    """Storage operations performed with the user's JWT."""

    async def metadata(self, path: str) -> tuple[int, str]: ...

    async def download_url(self, path: str, expires_in: int) -> str: ...

    async def delete(self, ruta: str) -> None: ...


@dataclass(frozen=True)
class AnalisisAPersistir:
    """The analysis result in its persisted form.

    Los tres ultimos campos son los que viajan a `bloques` y a
    `analisis_documentos`: `bloques` es la lista de bloques con su rango y
    sus datos estructurados, `resumenes` es un resumen por bloque y
    `riesgos` es la lista consolidada del analisis.
    """

    document_id: UUID
    plantilla_id: UUID
    plantilla_version: int
    modelo: str
    total_bloques: int
    resumen_ejecutivo: str
    risks: list[dict[str, Any]]
    resumenes: list[dict[str, Any]]
    chunks: list[dict[str, Any]]


class AnalisisRepository(Protocol):
    """Persist the result in **a single transaction**.

    Document, bloques, analisis e historial se escriben juntos: no puede
    quedar un documento sin bloques ni un analisis sin documento (CA-08).
    """

    async def save(self, analysis: AnalisisAPersistir) -> UUID: ...

    async def get(self, document_id: UUID) -> AnalisisGuardado | None: ...


@dataclass(frozen=True)
class CriterioListado:
    """Persistence filters for a page of documents."""

    page: int
    size: int
    status: str | None = None
    user_id: UUID | None = None
    organization_id: UUID | None = None
    plantilla_id: UUID | None = None


@dataclass(frozen=True)
class PaginaDocumentos:
    """Documents on one page and the total visible to the actor."""

    documentos: list[Document]
    total: int


@dataclass(frozen=True)
class ResumenBloque:
    """A block summary persisted as part of the analysis."""

    indice: int
    pages: str
    summary: str


@dataclass(frozen=True)
class AnalisisGuardado:
    """Persisted result before mapping it to the public DTO."""

    document_id: UUID
    total_bloques: int
    resumen_ejecutivo: str | None
    risks: list[dict[str, Any]]
    resumenes: list[ResumenBloque]
    plantilla_version: int | None


@dataclass(frozen=True)
class BloqueDocumento:
    """Queryable block data, with its source pages."""

    indice: int
    pages: str
    summary: str
    data: list[dict[str, Any]]


@dataclass(frozen=True)
class PaginaBloques:
    """Blocks on one page and the document total."""

    chunks: list[BloqueDocumento]
    total: int


@dataclass(frozen=True)
class TrabajoDocumento:
    """The latest job associated with a document."""

    id: UUID
    status: str
    progreso: int
    paso_actual: str | None
    duracion_ms: int | None
    error_mensaje: str | None
    iniciado_en: datetime | None
    finalizado_en: datetime | None


class TrabajoDocumentoRepository(Protocol):
    """Query the latest job for a visible document."""

    async def get_latest_job(self, document_id: UUID) -> TrabajoDocumento | None: ...


class BloqueRepository(Protocol):
    """Paginated query for the blocks associated with a document."""

    async def list_page(
        self, document_id: UUID, page: int, size: int
    ) -> PaginaBloques: ...
