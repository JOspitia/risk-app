"""PostgREST repositories for documents, using the actor's JWT."""

from __future__ import annotations

from datetime import UTC, date, datetime
from ipaddress import ip_address
from typing import Any
from uuid import UUID

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.columns import (
    CHUNK_QUERY_COLUMNS,
    DOCUMENT_ANALYSIS_QUERY_COLUMNS,
    DOCUMENT_QUERY_COLUMNS,
    JOB_DOCUMENT_QUERY_COLUMNS,
)
from app.domain.entities.document import Document
from app.domain.errors import (
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
    UnexpectedError,
)
from app.domain.ports.documents import (
    AnalisisAPersistir,
    AnalisisGuardado,
    BloqueDocumento,
    CriterioListado,
    PaginaBloques,
    PaginaDocumentos,
    ResumenBloque,
    TrabajoDocumento,
)

DOCUMENTS_TABLE = "documents"
ANALYSES_TABLE = "document_analyses"
CHUNKS_TABLE = "chunks"
JOBS_TABLE = "jobs"
# The Postgres function that persists the result in a single transaction.
SAVE_ANALYSIS_FUNCTION = "save_analysis"
DELETE_DOCUMENT_FUNCTION = "delete_document"


class DocumentoRepositorySupabase:
    """Implement the document port with end-user RLS."""

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def find_duplicate(self, user_id: UUID, sha256_hash: str) -> UUID | None:
        rows = await self._cliente.seleccionar(
            DOCUMENTS_TABLE,
            "id",
            {
                "user_id": f"eq.{user_id}",
                "sha256_hash": f"eq.{sha256_hash}",
                "deleted_at": "is.null",
            },
            limite=1,
        )
        return UUID(str(rows[0]["id"])) if rows else None

    async def create(self, document: Document) -> None:
        await self._cliente.insertar(
            DOCUMENTS_TABLE,
            {
                "id": str(document.id),
                "user_id": str(document.user_id),
                "organization_id": str(document.organization_id),
                "file_name": document.file_name,
                "sha256_hash": document.hash_sha256,
                "total_pages": document.total_pages,
                "size_bytes": document.size_bytes,
                "mime_type": document.mime_type,
                "processing_mode": "navegador_local",
                "status": "in_progress",
                "service": document.service,
                "service_version": document.service_version,
                "evaluation_name": document.assessment_name,
                "default_owner_name": document.default_owner_name,
                "default_owner_email": document.default_owner_email,
                "report_date": document.report_date.isoformat()
                if document.report_date
                else None,
                "due_date": document.expiration_date.isoformat()
                if document.expiration_date
                else None,
                "source_pentest_id": str(document.source_pentest_id)
                if document.source_pentest_id
                else None,
            },
        )

    async def get(self, user_id: UUID, document_id: UUID) -> Document | None:
        rows = await self._cliente.seleccionar(
            DOCUMENTS_TABLE,
            DOCUMENT_QUERY_COLUMNS,
            {
                "id": f"eq.{document_id}",
                "user_id": f"eq.{user_id}",
                "deleted_at": "is.null",
            },
            limite=1,
        )
        return _map_document(rows[0]) if rows else None

    async def get_visible(self, document_id: UUID) -> Document | None:
        """Return the document if the actor can view it.

        The filter is **RLS**, not `user_id`: visibility is determined by the
        actor's permission, organization, or a shared document. If RLS filters
        out the row, this returns no document and the use case responds with
        404 without confirming whether the identifier exists (SP-02).
        """
        rows = await self._cliente.seleccionar(
            DOCUMENTS_TABLE,
            DOCUMENT_QUERY_COLUMNS,
            {"id": f"eq.{document_id}", "deleted_at": "is.null"},
            limite=1,
        )
        return _map_document(rows[0]) if rows else None

    async def update_pending_metadata(
        self,
        user_id: UUID,
        document_id: UUID,
        file_name: str,
        sha256: str,
        total_pages: int,
        size_bytes: int,
        mime_type: str,
    ) -> None:
        """Replace metadata only while this owner's document remains unarchived."""
        rows_updated = await self._cliente.update(
            DOCUMENTS_TABLE,
            {
                "id": f"eq.{document_id}",
                "user_id": f"eq.{user_id}",
                "file_path": "is.null",
                "deleted_at": "is.null",
            },
            {
                "file_name": file_name,
                "sha256_hash": sha256,
                "total_pages": total_pages,
                "size_bytes": size_bytes,
                "mime_type": mime_type,
            },
        )
        if rows_updated == 0:
            raise ConflictError("The document is no longer pending upload")

    async def has_analysis(self, document_id: UUID) -> bool:
        rows = await self._cliente.seleccionar(
            ANALYSES_TABLE,
            "id",
            {"document_id": f"eq.{document_id}"},
            limite=1,
        )
        return bool(rows)

    async def list_page(self, criteria: CriterioListado) -> PaginaDocumentos:
        """Return one page of visible documents and their total count.

        The use case resolves the scope before calling this method:
        `user_id` for personal documents or `organization_id` for the
        organization. RLS still determines which rows the actor can see.
        """
        filters: dict[str, str] = {"deleted_at": "is.null"}
        if criteria.status is not None:
            filters["status"] = f"eq.{criteria.status}"
        if criteria.user_id is not None:
            filters["user_id"] = f"eq.{criteria.user_id}"
        if criteria.organization_id is not None:
            filters["organization_id"] = f"eq.{criteria.organization_id}"
        if criteria.plantilla_id is not None:
            document_ids = await self._documents_for_template(criteria.plantilla_id)
            if not document_ids:
                return PaginaDocumentos(documentos=[], total=0)
            filters["id"] = (
                "in.(" + ",".join(str(document_id) for document_id in document_ids) + ")"
            )

        rows, total = await self._cliente.seleccionar_paginado(
            DOCUMENTS_TABLE,
            DOCUMENT_QUERY_COLUMNS,
            filters,
            orden="created_at.desc",
            page=criteria.page,
            size=criteria.size,
        )
        return PaginaDocumentos(
            documentos=[_map_document(row) for row in rows],
            total=total,
        )

    async def _documents_for_template(self, template_id: UUID) -> list[UUID]:
        """Return the documents analyzed with a template.

        The template filter cannot be applied to the `documents` query because
        the template belongs to an analysis. Query analyses under the same RLS
        policy and filter by their document IDs.
        """
        documents: dict[UUID, None] = {}
        for table in (ANALYSES_TABLE, "analysis_history"):
            rows = await self._cliente.seleccionar(
                table,
                "document_id",
                {"template_id": f"eq.{template_id}"},
                limite=1000,
            )
            for row in rows:
                documents[UUID(str(row["document_id"]))] = None
        return list(documents)

    async def confirm_file(
        self,
        user_id: UUID,
        document_id: UUID,
        file_path: str,
        size_bytes: int,
        mime_type: str,
    ) -> None:
        """Attach the archived object to the document.

        The write is **verified**: if the `PATCH` updates no rows, the document
        no longer exists (it may have been deleted between the read and write),
        and reporting a successful archive would be incorrect.
        """
        rows_updated = await self._cliente.update(
            DOCUMENTS_TABLE,
            {
                "id": f"eq.{document_id}",
                "user_id": f"eq.{user_id}",
                "deleted_at": "is.null",
            },
            {
                "file_path": file_path,
                "size_bytes": size_bytes,
                "mime_type": mime_type,
                "archived_at": datetime.now(UTC).isoformat(),
            },
        )
        if rows_updated == 0:
            raise NotFoundError("The document no longer exists")

    async def delete(
        self,
        document_id: UUID,
        ip: str | None,
        user_agent: str | None,
    ) -> None:
        """Mark the document as deleted and clean up its dependents in one RPC."""
        try:
            ip_auditoria = str(ip_address(ip)) if ip is not None else None
        except ValueError:
            # Test clients, misconfigured proxies, and invalid internal hosts
            # must not roll back deletion because of an inet column.
            ip_auditoria = None
        try:
            await self._cliente.llamar_rpc(
            DELETE_DOCUMENT_FUNCTION,
                {
                    "p_document_id": str(document_id),
                    "p_ip": ip_auditoria,
                    "p_user_agent": user_agent,
                },
            )
        except UnexpectedError as error:
            details = error.detail or ""
            if "document_not_found" in details:
                raise NotFoundError("The document does not exist") from error
            if "document_delete_permission_required" in details:
                raise ForbiddenError(
                    "You do not have permission to delete this document"
                ) from error
            raise


class AnalisisRepositorySupabase:
    """Implement the analysis port through the `save_analysis` RPC.

    The RPC is `security definer` and performs the complete unit of work:
    document, chunks, analysis, and history, plus job completion when one
    exists (CA-08 and ADR-29).
    """

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def save(self, analysis: AnalisisAPersistir) -> UUID:
        """Persist the result and return the analysis identifier."""
        try:
            result = await self._cliente.llamar_rpc(
                SAVE_ANALYSIS_FUNCTION,
                {
                    "p_document_id": str(analysis.document_id),
                    "p_template_id": str(analysis.plantilla_id),
                    "p_template_version": analysis.plantilla_version,
                    "p_model": analysis.modelo,
                    "p_total_chunks": analysis.total_bloques,
                    "p_executive_summary": analysis.resumen_ejecutivo,
                    "p_risks": [_risk_to_sql(risk) for risk in analysis.risks],
                    "p_summaries": [_summary_to_sql(summary) for summary in analysis.resumenes],
                    "p_chunks": [_chunk_to_sql(chunk) for chunk in analysis.chunks],
                },
            )
        except UnexpectedError as error:
            raise _map_function_error(error) from error
        return UUID(str(result))
    async def get(self, document_id: UUID) -> AnalisisGuardado | None:
        """Return the persisted analysis if it exists and is visible to the actor.

        RLS on `document_analyses` exposes only analyses of documents the actor
        can see. If no analysis exists (for example, while processing or after
        an error), return no result and let the use case respond with 404
        (SP-11 and SP-12).
        """
        rows = await self._cliente.seleccionar(
            ANALYSES_TABLE,
            DOCUMENT_ANALYSIS_QUERY_COLUMNS,
            {"document_id": f"eq.{document_id}"},
            limite=1,
        )
        if not rows:
            return None
        row = rows[0]
        summaries = row.get("summaries")
        return AnalisisGuardado(
            document_id=UUID(str(row["document_id"])),
            total_bloques=int(row.get("total_chunks") or 0),
            resumen_ejecutivo=(
                str(row["executive_summary"]) if row.get("executive_summary") else None
            ),
            risks=list(row.get("risks") or []),
            resumenes=[
                ResumenBloque(
                    indice=int(summary.get("chunk_index", 0)),
                    pages=str(summary.get("paginas", "")),
                    summary=str(summary.get("summary", "")),
                )
                for summary in (summaries if isinstance(summaries, list) else [])
            ],
            plantilla_version=(
                int(row["template_version"]) if row.get("template_version") else None
            ),
        )


def _chunk_to_sql(chunk: dict[str, Any]) -> dict[str, Any]:
    """Translate the application chunk DTO to the `save_analysis` SQL contract."""
    return {
        "chunk_index": chunk["indice"],
        "start_page": chunk["pagina_inicio"],
        "end_page": chunk["pagina_fin"],
        "summary": chunk["resumen"],
        "structured_data": [
            _risk_to_sql(risk)
            for risk in chunk.get("datos_estructurados", chunk.get("items_estructurados", []))
        ],
    }


def _risk_to_sql(risk: dict[str, Any]) -> dict[str, Any]:
    """Translate the application risk DTO to the English SQL JSON contract."""
    evidence = risk.get("evidencia", risk.get("evidence", {}))
    return {
        "key": risk.get("clave", risk.get("key", "")),
        "title": risk.get("titulo", risk.get("title", "")),
        "description": risk.get("descripcion", risk.get("description", "")),
        "confidence": risk.get("confianza", risk.get("confidence")),
        "evidence": {
            "pages": evidence.get("paginas", evidence.get("pages", [])),
            "quote": evidence.get("cita", evidence.get("quote", "")),
        },
        "data": risk.get("datos", risk.get("data", {})),
    }


def _summary_to_sql(summary: dict[str, Any]) -> dict[str, Any]:
    """Translate an application chunk summary to its English JSON shape."""
    return {
        "chunk_index": summary.get("indice", summary.get("chunk_index", 0)),
        "pages": summary.get("paginas", summary.get("pages", "")),
        "summary": summary.get("resumen", summary.get("summary", "")),
        "items": [
            _risk_to_sql(risk) for risk in summary.get("items", summary.get("risks", []))
        ],
    }


class BloqueRepositorySupabase:
    """Document chunks, including each data point's source page (CA-09)."""

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def list_page(
        self,
        document_id: UUID,
        page: int,
        size: int,
    ) -> PaginaBloques:
        rows, total = await self._cliente.seleccionar_paginado(
            CHUNKS_TABLE,
            CHUNK_QUERY_COLUMNS,
            {"document_id": f"eq.{document_id}"},
            orden="chunk_index.asc",
            page=page,
            size=size,
        )
        return PaginaBloques(
            chunks=[
                BloqueDocumento(
                    indice=int(row.get("chunk_index", 0)),
                    pages=f"{row.get('start_page')}-{row.get('end_page')}",
                    summary=str(row.get("summary") or ""),
                    data=list(row.get("structured_data") or []),
                )
                for row in rows
            ],
            total=total,
        )


class TrabajoDocumentoRepositorySupabase:
    """The latest job for a document: its analysis progress (CA-10).

    A document can have multiple jobs, one per attempt. The relevant job is
    **the latest one**, with the most recent `created_at`.
    """

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def get_latest_job(self, document_id: UUID) -> TrabajoDocumento | None:
        rows = await self._cliente.seleccionar(
            JOBS_TABLE,
            JOB_DOCUMENT_QUERY_COLUMNS,
            {"document_id": f"eq.{document_id}", "deleted_at": "is.null"},
            orden="created_at.desc",
            limite=1,
        )
        if not rows:
            return None
        row = rows[0]
        return TrabajoDocumento(
            id=UUID(str(row["id"])),
            status=str(row.get("status") or ""),
            progreso=int(row.get("progress") or 0),
            paso_actual=(str(row["current_step"]) if row.get("current_step") else None),
            duracion_ms=(int(row["duration_ms"]) if row.get("duration_ms") else None),
            error_mensaje=(str(row["error_message"]) if row.get("error_message") else None),
            iniciado_en=_parse_datetime(row.get("started_at")),
            finalizado_en=_parse_datetime(row.get("finished_at")),
        )


def _parse_datetime(value: Any) -> datetime | None:
    """Parse an optional datetime value."""
    if not value:
        return None
    return datetime.fromisoformat(str(value))


def _map_function_error(error: UnexpectedError) -> DomainError:
    """Map a function rejection to the corresponding domain error.

    The function checks document ownership and permissions in its body. Its
    errors arrive here as generic errors because the function-code mapping is
    handled by the PostgREST client. This maps the two rejections the use case
    can encounter: a document that does not belong to the actor and a missing
    permission.
    """
    details = error.detail or ""
    if "document not found or does not belong to the user" in details.lower():
        return NotFoundError(details)
    if "permission to analyze is required" in details.lower():
        return ForbiddenError(details)
    return error


def _map_document(row: dict[str, Any]) -> Document:
    archived_at = row.get("archived_at")
    organization_id = row.get("organization_id")
    return Document(
        id=UUID(str(row["id"])),
        user_id=UUID(str(row["user_id"])),
        organization_id=UUID(str(organization_id)) if organization_id is not None else None,
        file_name=str(row["file_name"]),
        hash_sha256=str(row["sha256_hash"]),
        total_pages=int(row["total_pages"] or 0),
        size_bytes=int(row["size_bytes"] or 0),
        storage_path=str(row["file_path"]) if row.get("file_path") else None,
        mime_type=str(row.get("mime_type") or "application/pdf"),
        archived_at=datetime.fromisoformat(str(archived_at)) if archived_at else None,
        status=str(row.get("status") or "in_progress"),
        error_message=str(row["error_message"]) if row.get("error_message") else None,
        created_at=_parse_datetime(row.get("created_at")),
        updated_at=_parse_datetime(row.get("updated_at")),
        service=str(row["service"]) if row.get("service") else None,
        service_version=str(row["service_version"]) if row.get("service_version") else None,
        assessment_name=str(row["evaluation_name"]) if row.get("evaluation_name") else None,
        default_owner_name=(
            str(row["default_owner_name"]) if row.get("default_owner_name") else None
        ),
        default_owner_email=(
            str(row["default_owner_email"]) if row.get("default_owner_email") else None
        ),
        report_date=date.fromisoformat(str(row["report_date"])) if row.get("report_date") else None,
        expiration_date=date.fromisoformat(str(row["due_date"])) if row.get("due_date") else None,
        source_pentest_id=(
            UUID(str(row["source_pentest_id"])) if row.get("source_pentest_id") else None
        ),
    )
