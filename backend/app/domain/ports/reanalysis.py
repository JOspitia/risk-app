"""Read and open ports for reanalysis (HU-10, T2).

Reanalysis needs three capabilities not provided by the existing ports:

1. **The document and its state.** The `Document` entity does not include
   `status` (state belongs to the table, not the document domain entity), and
   the state distinguishes an ongoing analysis from a completed one (SP-03,
   SP-08). This is why a dedicated port exists; the document entity is unchanged.
2. **The current and previous analyses.** They are stored in
   `document_analyses` and `analysis_history` and are compared (CA-12).
3. **Opening the reanalysis job**, an atomic operation performed by the Postgres
   function `open_reanalysis` (migration 027).

These projections live here rather than in `domain/entities/` because they
represent rows returned by the port, not entities with their own business rules.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID


@dataclass(frozen=True)
class DocumentForReanalysis:
    """The document with the data needed for reanalysis.

    `status` is the state in the `documents` table: `in_progress`,
    `completed`, or `error`. `file_path` is the object path in the
    private bucket; null means the file is not archived (SP-01).
    """

    id: UUID
    user_id: UUID
    organization_id: UUID | None
    status: str
    file_path: str | None


@dataclass(frozen=True)
class CurrentAnalysis:
    """An analysis with the fields required for comparison.

    Used for both analyses being compared: the current one
    (`document_analyses`) and the previous one (`analysis_history`). Both
    have the same shape and therefore share this projection.
    """

    id: UUID
    document_id: UUID
    template_id: UUID | None
    template_version: int | None
    risks: list[dict[str, Any]]


@dataclass(frozen=True)
class ReanalysisJob:
    """The newly opened reanalysis job (CA-03).

    `type` is `reanalysis`; the original analysis job is not modified.
    """

    id: UUID
    document_id: UUID
    type: str
    status: str


class ReanalysisRepository(Protocol):
    """What reanalysis needs to read and open."""

    async def get_document(
        self, user_id: UUID, document_id: UUID
    ) -> DocumentForReanalysis | None: ...

    async def get_current_analysis(self, document_id: UUID) -> CurrentAnalysis | None: ...

    async def get_previous_analysis(self, document_id: UUID) -> CurrentAnalysis | None: ...

    async def open_job(
        self, document_id: UUID, template_id: UUID, template_version: int
    ) -> ReanalysisJob: ...


class AnalysisQuery(Protocol):
    """Read-only access to the two analyses being compared.

    This is a separate port because analysis registration must read the
    current analysis **before** saving the new one (the current analysis is
    the "previous" one in the comparison, CA-07) and does not open a job.
    """

    async def get_current_analysis(self, document_id: UUID) -> CurrentAnalysis | None: ...

    async def get_previous_analysis(self, document_id: UUID) -> CurrentAnalysis | None: ...
