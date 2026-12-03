"""PostgREST adapter for reanalysis (HU-10, T2).

Reads use PostgREST with the **user's JWT**: RLS determines which rows are
visible, not application code. Both analysis tables have read policies, so the
actor can read analyses they are authorized to see.

Opening a job is an atomic operation performed by the Postgres function
`open_reanalysis` (migration 027). It checks permissions, ownership, archived
file, status, and template **inside the transaction**. Rejections arrive as
exceptions and are mapped to their domain errors here, as in
`adapters/supabase/jobs.py` for `open_job`.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.columns import (
    ANALYSIS_COLUMNS,
    REANALYSIS_DOCUMENT_COLUMNS,
)
from app.domain.errors import (
    ConflictError,
    DocumentInProgressError,
    DocumentNotArchivedError,
    DomainError,
    ForbiddenError,
    InactiveTemplateError,
    NotFoundError,
    UnchangedTemplateError,
    UnexpectedError,
)
from app.domain.ports.reanalysis import (
    AnalisisVigente,
    DocumentoParaReanalisis,
    TrabajoReanalisis,
)

DOCUMENTS_TABLE = "documents"
ANALYSES_TABLE = "document_analyses"
ANALYSIS_HISTORY_TABLE = "analysis_history"

# The Postgres function that opens the reanalysis job.
OPEN_REANALYSIS_FUNCTION = "open_reanalysis"


class ReanalysisRepositorySupabase:
    """Implement reanalysis ports with the actor's JWT.

    This also implements `AnalisisConsulta`: both analyses being compared use
    the same queries, so the adapter serves both ports.
    """

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def get_document(
        self,
        user_id: UUID,
        document_id: UUID,
    ) -> DocumentoParaReanalisis | None:
        """Return the actor's document, status, and archived file path.

        Filtering by `user_id` and `deleted_at` is part of the port: another
        user's document **does not exist** for this actor (SP-10).
        """
        rows = await self._cliente.seleccionar(
            DOCUMENTS_TABLE,
            REANALYSIS_DOCUMENT_COLUMNS,
            {
                "id": f"eq.{document_id}",
                "user_id": f"eq.{user_id}",
                "deleted_at": "is.null",
            },
            limite=1,
        )
        return _map_document(rows[0]) if rows else None

    async def get_current_analysis(self, document_id: UUID) -> AnalisisVigente | None:
        """Return the document's current analysis; there is one per document."""
        rows = await self._cliente.seleccionar(
            ANALYSES_TABLE,
            ANALYSIS_COLUMNS,
            {"document_id": f"eq.{document_id}"},
            limite=1,
        )
        return _map_analysis(rows[0]) if rows else None

    async def get_previous_analysis(self, document_id: UUID) -> AnalisisVigente | None:
        """Return the analysis replaced by the current one.

        The history entry is located by `replaced_by`, which points to the
        current analysis that replaced it. Without this filter, history could
        contain multiple entries and compare analyses that did not replace
        each other (EC-01).
        """
        current_analysis = await self.get_current_analysis(document_id)
        if current_analysis is None:
            return None
        rows = await self._cliente.seleccionar(
            ANALYSIS_HISTORY_TABLE,
            ANALYSIS_COLUMNS,
            {
                "document_id": f"eq.{document_id}",
                "replaced_by": f"eq.{current_analysis.id}",
            },
            limite=1,
        )
        return _map_analysis(rows[0]) if rows else None

    async def open_job(
        self,
        document_id: UUID,
        template_id: UUID,
        template_version: int,
    ) -> TrabajoReanalisis:
        """Open the reanalysis job (CA-03).

        The function checks permissions, ownership, archived file, status,
        active template, and whether the template has changed. Its rejections
        are mapped to the corresponding domain errors here.
        """
        try:
            row = await self._cliente.llamar_rpc(
                OPEN_REANALYSIS_FUNCTION,
                {
                    "p_document_id": str(document_id),
                    "p_template_id": str(template_id),
                    "p_template_version": template_version,
                },
            )
        except DomainError as error:
            mapped_error = _map_function_error(error)
            if mapped_error is error:
                raise
            raise mapped_error from error
        if not isinstance(row, dict):
            raise UnexpectedError("Could not open the reanalysis job")
        return TrabajoReanalisis(
            id=UUID(str(row["id"])),
            document_id=UUID(str(row["document_id"])),
            tipo=str(row.get("type") or "reanalysis"),
            status=str(row.get("status") or "queued"),
        )


def _map_function_error(error: DomainError) -> DomainError:
    """Map a function rejection to the corresponding domain error.

    The function rejects with a readable code in its message
    (`permission_denied`, `document_not_archived`, ...). The transport wraps
    it in a generic error, so the code is matched here.

    Unknown errors are returned unchanged: an unrecognized failure remains a
    failure, and its details are preserved.
    """
    details = getattr(error, "detail", None) or str(error)
    if "permission_denied" in details:
        return ForbiddenError(details)
    if "document_not_found" in details:
        return NotFoundError(details)
    if "document_not_archived" in details:
        return DocumentNotArchivedError()
    if "document_not_completed" in details:
        return DocumentInProgressError()
    if "job_already_active" in details:
        return ConflictError("An active job already exists for this document")
    if "template_not_active" in details:
        return InactiveTemplateError(details)
    if "document_has_no_analysis" in details:
        return ConflictError("The document has no previous analysis to reanalyze")
    if "template_unchanged" in details:
        return UnchangedTemplateError()
    return error


def _map_document(row: dict[str, Any]) -> DocumentoParaReanalisis:
    """Map a `documents` row to the port projection."""
    organization_id = row.get("organization_id")
    file_path = row.get("file_path")
    return DocumentoParaReanalisis(
        id=UUID(str(row["id"])),
        user_id=UUID(str(row["user_id"])),
        organization_id=UUID(str(organization_id)) if organization_id else None,
        status=str(row.get("status") or ""),
        ruta_archivo=str(file_path) if file_path else None,
    )


def _map_analysis(row: dict[str, Any]) -> AnalisisVigente:
    """Map a current or historical analysis row to the port projection."""
    template_id = row.get("template_id")
    template_version = row.get("template_version")
    risks = row.get("risks")
    return AnalisisVigente(
        id=UUID(str(row["id"])),
        document_id=UUID(str(row["document_id"])),
        plantilla_id=UUID(str(template_id)) if template_id else None,
        plantilla_version=int(template_version) if template_version is not None else None,
        risks=[_risk_from_sql(risk) for risk in risks if isinstance(risk, dict)]
        if isinstance(risks, list)
        else [],
    )


def _risk_from_sql(risk: dict[str, Any]) -> dict[str, Any]:
    """Translate the persisted English risk JSON into the domain projection."""
    evidence = risk.get("evidence")
    evidence = evidence if isinstance(evidence, dict) else {}
    return {
        "clave": risk.get("key", ""),
        "titulo": risk.get("title", ""),
        "datos": risk.get("data", {}),
        "evidencia": {
            "paginas": evidence.get("pages", []),
            "cita": evidence.get("quote", ""),
        },
        "confianza": risk.get("confidence"),
    }
