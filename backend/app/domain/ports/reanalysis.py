"""Read and open ports for reanalysis (HU-10, T2).

Reanalysis needs three capabilities not provided by the existing ports:

1. **The document and its state.** The `Document` entity does not include
   `estado` (state belongs to the table, not the document domain entity), and
   the state distinguishes an ongoing analysis from a completed one (SP-03,
   SP-08). This is why a dedicated port exists; the document entity is unchanged.
2. **The current and previous analyses.** They are stored in
   `analisis_documentos` and `analisis_historial` and are compared (CA-12).
3. **Opening the reanalysis job**, an atomic operation performed by the Postgres
   function `abrir_reanalisis` (migration 027).

These projections live here rather than in `domain/entities/` because they
represent rows returned by the port, not entities with their own business rules.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID


@dataclass(frozen=True)
class DocumentoParaReanalisis:
    """The document with the data needed for reanalysis.

    `estado` is the state in the `documentos` table: `en_proceso`,
    `completado`, or `error`. `ruta_archivo` is the object path in the
    private bucket; null means the file is not archived (SP-01).
    """

    id: UUID
    user_id: UUID
    organization_id: UUID | None
    status: str
    ruta_archivo: str | None


@dataclass(frozen=True)
class AnalisisVigente:
    """An analysis with the fields required for comparison.

    Used for both analyses being compared: the current one
    (`analisis_documentos`) and the previous one (`analisis_historial`). Both
    have the same shape and therefore share this projection.
    """

    id: UUID
    document_id: UUID
    plantilla_id: UUID | None
    plantilla_version: int | None
    risks: list[dict[str, Any]]


@dataclass(frozen=True)
class TrabajoReanalisis:
    """The newly opened reanalysis job (CA-03).

    `tipo` is `reanalisis`; the original analysis job is not modified.
    """

    id: UUID
    document_id: UUID
    tipo: str
    status: str


class ReanalisisRepository(Protocol):
    """What reanalysis needs to read and open."""

    async def get_document(
        self, user_id: UUID, document_id: UUID
    ) -> DocumentoParaReanalisis | None: ...

    async def get_current_analysis(self, document_id: UUID) -> AnalisisVigente | None: ...

    async def get_previous_analysis(self, document_id: UUID) -> AnalisisVigente | None: ...

    async def open_job(
        self, document_id: UUID, template_id: UUID, template_version: int
    ) -> TrabajoReanalisis: ...


class AnalisisConsulta(Protocol):
    """Read-only access to the two analyses being compared.

    This is a separate port because analysis registration must read the
    current analysis **before** saving the new one (the current analysis is
    the "previous" one in the comparison, CA-07) and does not open a job.
    """

    async def get_current_analysis(self, document_id: UUID) -> AnalisisVigente | None: ...

    async def get_previous_analysis(self, document_id: UUID) -> AnalisisVigente | None: ...
