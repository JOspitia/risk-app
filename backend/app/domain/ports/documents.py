"""Persistence ports for documents and private storage."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from app.domain.entities.document import Document


class DocumentRepository(Protocol):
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

    async def list_page(self, criteria: ListCriteria) -> DocumentPage: ...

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


class PrivateFile(Protocol):
    """Storage operations performed with the user's JWT."""

    async def metadata(self, path: str) -> tuple[int, str]: ...

    async def download_url(self, path: str, expires_in: int) -> str: ...

    async def delete(self, path: str) -> None: ...


@dataclass(frozen=True)
class AnalysisToPersist:
    """The analysis result in its persisted form.

    The last three fields are the ones written to `chunks` and
    `document_analyses`: `chunks` is the list of blocks with their range and
    their structured data, `summaries` is one summary per block, and
    `risks` is the consolidated analysis list.
    """

    document_id: UUID
    template_id: UUID
    template_version: int
    model: str
    total_blocks: int
    executive_summary: str
    risks: list[dict[str, Any]]
    summaries: list[dict[str, Any]]
    chunks: list[dict[str, Any]]


class AnalysisRepository(Protocol):
    """Persist the result in **a single transaction**.

    Document, chunks, analysis, and history are written together: there cannot
    be a document without chunks or an analysis without a document (CA-08).
    """

    async def save(self, analysis: AnalysisToPersist) -> UUID: ...

    async def get(self, document_id: UUID) -> SavedAnalysis | None: ...


@dataclass(frozen=True)
class ListCriteria:
    """Persistence filters for a page of documents."""

    page: int
    size: int
    status: str | None = None
    user_id: UUID | None = None
    organization_id: UUID | None = None
    template_id: UUID | None = None


@dataclass(frozen=True)
class DocumentPage:
    """Documents on one page and the total visible to the actor."""

    documents: list[Document]
    total: int


@dataclass(frozen=True)
class BlockSummary:
    """A block summary persisted as part of the analysis."""

    index: int
    pages: str
    summary: str


@dataclass(frozen=True)
class SavedAnalysis:
    """Persisted result before mapping it to the public DTO.

    `template_name` is `None` when the template that produced the analysis is
    not visible to the actor or no longer exists; `analyzed_at` is `None` when
    the timestamp is unknown.
    """

    document_id: UUID
    total_blocks: int
    executive_summary: str | None
    risks: list[dict[str, Any]]
    summaries: list[BlockSummary]
    template_version: int | None
    template_name: str | None = None
    analyzed_at: datetime | None = None


@dataclass(frozen=True)
class DocumentBlock:
    """Queryable block data, with its source pages."""

    index: int
    pages: str
    summary: str
    data: list[dict[str, Any]]


@dataclass(frozen=True)
class BlockPage:
    """Blocks on one page and the document total."""

    chunks: list[DocumentBlock]
    total: int


@dataclass(frozen=True)
class DocumentJob:
    """The latest job associated with a document."""

    id: UUID
    status: str
    progress: int
    current_step: str | None
    duration_ms: int | None
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None


class DocumentJobRepository(Protocol):
    """Query the latest job for a visible document."""

    async def get_latest_job(self, document_id: UUID) -> DocumentJob | None: ...


class BlockRepository(Protocol):
    """Paginated query for the blocks associated with a document."""

    async def list_page(self, document_id: UUID, page: int, size: int) -> BlockPage: ...
