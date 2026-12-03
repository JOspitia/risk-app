"""Document use cases: permission, duplicates, storage, and filenames (HU-06).

These tests cover the use case's **decisions**: which permission it requires,
what it writes, and what it returns. Ports use in-memory doubles that count
calls, because a test that only checks the result cannot distinguish
"storage was not called" from "storage was called and ignored".

| Test | Covers |
|---|---|
| `test_url_is_not_signed_without_permission` | CA-09 |
| `test_document_is_not_queried_without_permission` | CA-09, ADR-30 |
| `test_document_is_queried_by_rls_visibility` | CA-09, ADR-30 |
| `test_default_scope_lists_the_whole_organization` | SP-04 |
| `test_unique_constraint_conflict_is_409` | CE-08, D1 |
| `test_existing_duplicate_includes_its_identifier` | CA-05, SP-03 |
| `test_already_archived_document_is_not_rewritten` | CA-10, D2 |
| `test_unsaved_write_is_not_reported_as_archived` | D2 |
| `test_disappearing_document_is_not_reported_as_archived` | D2 |
| `test_hostile_filename_is_sanitized_when_saved` | CE-01, D11 |
| `test_client_filename_is_not_used_as_object_name` | CE-01, CA-11 |
| `test_response_includes_comparison_with_previous_analysis` | CA-07, CA-12 |
| `test_no_previous_analysis_means_no_comparison` | CA-07 |
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.documents import DocumentoRepositorySupabase
from app.application.audit.context import AuditContext
from app.application.use_cases.documents import (
    ConfirmarArchivoDocumento,
    DescargarArchivoDocumento,
    FiltrosListado,
    ListarDocumentos,
    RegistrarAnalisis,
    RegistrarAnalisisCommand,
    RegistrarDocumento,
    RegistroDocumentoCommand,
    VerificarReintentoDocumento,
)
from app.domain.entities.audit import EventoAuditoria
from app.domain.entities.document import Document
from app.domain.errors import (
    ConflictError,
    DuplicateDocumentError,
    ForbiddenError,
    NotFoundError,
)
from app.domain.ports.documents import (
    AnalisisAPersistir,
    CriterioListado,
    PaginaDocumentos,
)
from app.domain.ports.reanalysis import AnalisisVigente
from app.domain.ports.templates import PlantillaExtraccion
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

URL = "https://ejemplo.supabase.co/rest/v1/"
USER_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZATION_ID = UUID("c41a0000-0000-4000-8000-000000000001")
DOCUMENT_ID = UUID("d81a0000-0000-4000-8000-000000000002")
MAX_BYTES = 50 * 1024 * 1024


class InMemoryStorage:
    """In-memory storage port that counts calls."""

    def __init__(self, size: int = 256, mime_type: str = "application/pdf") -> None:
        self._size = size
        self._mime_type = mime_type
        self.metadata_calls: list[str] = []
        self.signed_url_calls: list[tuple[str, int]] = []

    async def metadata(self, path: str) -> tuple[int, str]:
        self.metadata_calls.append(path)
        return self._size, self._mime_type

    async def download_url(self, path: str, expires_in: int) -> str:
        self.signed_url_calls.append((path, expires_in))
        return f"https://ejemplo.supabase.co/storage/v1/object/sign/documentos/{path}"


class InMemoryDocuments:
    """In-memory document port."""

    def __init__(
        self,
        document: Document | None = None,
        persists: bool = True,
        disappears_on_confirmation: bool = False,
    ) -> None:
        self.document = document
        self.persists = persists
        self.disappears_on_confirmation = disappears_on_confirmation
        self.created: list[Document] = []
        self.confirmations: list[str] = []
        self.reads: list[UUID] = []
        self.visible_reads: list[UUID] = []
        self.listing_criteria: list[CriterioListado] = []
        self.duplicate: UUID | None = None
        self.analysis_exists = False
        self.create_error: Exception | None = None

    async def find_duplicate(self, user_id: UUID, hash_sha256: str) -> UUID | None:
        return self.duplicate

    async def create(self, document: Document) -> None:
        if self.create_error is not None:
            raise self.create_error
        self.created.append(document)
        self.document = document

    async def get(self, user_id: UUID, document_id: UUID) -> Document | None:
        self.reads.append(document_id)
        return self.document

    async def get_visible(self, document_id: UUID) -> Document | None:
        self.visible_reads.append(document_id)
        return self.document

    async def update_pending_metadata(
        self, user_id: UUID, document_id: UUID, file_name: str, sha256: str,
        total_pages: int, size_bytes: int, mime_type: str,
    ) -> None:
        if self.document is None or self.document.storage_path is not None:
            raise ConflictError("The document is no longer pending upload")
        self.document = replace(
            self.document,
            file_name=file_name,
            hash_sha256=sha256,
            total_pages=total_pages,
            size_bytes=size_bytes,
            mime_type=mime_type,
        )

    async def has_analysis(self, document_id: UUID) -> bool:
        return self.analysis_exists

    async def list_page(self, criteria: CriterioListado) -> PaginaDocumentos:
        self.listing_criteria.append(criteria)
        return PaginaDocumentos(documentos=[], total=0)

    async def confirm_file(
        self,
        user_id: UUID,
        document_id: UUID,
        path: str,
        size_bytes: int,
        mime_type: str,
    ) -> None:
        self.confirmations.append(path)
        if self.disappears_on_confirmation:
            self.document = None
            return
        if self.persists and self.document is not None:
            self.document = replace(
                self.document,
                storage_path=path,
                size_bytes=size_bytes,
                mime_type=mime_type,
                archived_at=datetime.now(UTC),
            )


class InMemoryAudit:
    """In-memory audit-log port."""

    def __init__(self) -> None:
        self.events: list[EventoAuditoria] = []

    async def record(self, event: EventoAuditoria) -> None:
        self.events.append(event)


class InMemoryJobs:
    """In-memory job port: the listing only reads it for running documents."""

    async def get_latest_job(self, document_id: UUID) -> None:
        return None


def _document(**changes: object) -> Document:
    """A registered document that has not been archived."""
    base: dict[str, object] = {
        "id": DOCUMENT_ID,
        "user_id": USER_ID,
        "organization_id": ORGANIZATION_ID,
        "file_name": "report.pdf",
        "hash_sha256": "a" * 64,
        "total_pages": 1,
        "size_bytes": 256,
    }
    base.update(changes)
    return Document(**base)  # type: ignore[arg-type]


def _context(*permissions: str) -> AuditContext:
    """The actor's context with the supplied permissions."""
    return AuditContext(
        user_id=USER_ID,
        name="Ana Prueba",
        organization_id=ORGANIZATION_ID,
        permissions=Permissions(permissions),
    )


def _registration(
    name: str = "report.pdf",
    hash_sha256: str = "a" * 64,
) -> RegistroDocumentoCommand:
    return RegistroDocumentoCommand(
        file_name=name,
        hash_sha256=hash_sha256,
        total_pages=1,
        tamano_bytes=256,
        type_name_mime="application/pdf",
        servicio="Example service",
        version_servicio="1.0",
        evaluation_name="Example report",
        owner_defecto_nombre="Test Owner",
        owner_defecto_email="owner@example.com",
    )


class TestDownloadWithoutPermission:
    """CA-09: downloading is unavailable without `files.download`."""

    async def test_url_is_not_signed_without_permission(self) -> None:
        """The permission is checked before requesting a signed URL."""
        storage = InMemoryStorage()
        documents = InMemoryDocuments(_document())
        use_case = DescargarArchivoDocumento(
            documents=documents,
            archivos=storage,
            audit=InMemoryAudit(),
        )

        with pytest.raises(ForbiddenError) as error:
            await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert error.value.http_status == 403
        assert error.value.code == "forbidden"
        assert storage.signed_url_calls == []

    async def test_document_is_not_queried_without_permission(self) -> None:
        """ADR-30 order: check the permission first, then query the row."""
        documents = InMemoryDocuments(_document())
        use_case = DescargarArchivoDocumento(
            documents=documents,
            archivos=InMemoryStorage(),
            audit=InMemoryAudit(),
        )

        with pytest.raises(ForbiddenError):
            await use_case.execute(DOCUMENT_ID, _context("documents.view"))

        assert documents.reads == []
        assert documents.visible_reads == []

    async def test_document_is_queried_by_rls_visibility(self) -> None:
        """The download reads the row by RLS visibility, not by owner."""
        document = _document(storage_path="documents/organization/report.pdf")
        documents = InMemoryDocuments(document)
        files = InMemoryStorage()
        use_case = DescargarArchivoDocumento(
            documents=documents,
            archivos=files,
            audit=InMemoryAudit(),
        )

        await use_case.execute(DOCUMENT_ID, _context("files.download"))

        assert documents.reads == []
        assert documents.visible_reads == [DOCUMENT_ID]
        assert files.signed_url_calls == [(document.storage_path, 3600)]


class TestDefaultListingScope:
    """SP-04: the organization is the default scope, and the permission rules it."""

    async def test_default_scope_lists_the_whole_organization(self) -> None:
        """Without an explicit scope, the listing covers the organization."""
        documents = InMemoryDocuments()
        use_case = ListarDocumentos(documents=documents, jobs=InMemoryJobs())

        await use_case.execute(
            FiltrosListado(),
            _context("documents.view", "analyses.view_all"),
        )

        assert documents.listing_criteria[0].user_id is None
        assert documents.listing_criteria[0].organization_id == ORGANIZATION_ID

    async def test_scope_without_view_all_permission_lists_only_own_documents(self) -> None:
        """Without `analyses.view_all`, the scope narrows to the requester (SP-04)."""
        documents = InMemoryDocuments()
        use_case = ListarDocumentos(documents=documents, jobs=InMemoryJobs())

        await use_case.execute(FiltrosListado(), _context("documents.view"))

        assert documents.listing_criteria[0].user_id == USER_ID
        assert documents.listing_criteria[0].organization_id is None


class TestDuplicateRace:
    """CE-08: concurrent registrations of the same hash return 409, not 500."""

    async def test_unique_constraint_conflict_is_409(self) -> None:
        """The unique index rejects the second registration as a conflict."""
        documents = InMemoryDocuments()
        documents.create_error = ConflictError(
            'duplicate key value violates unique constraint "documentos_hash_unico"',
        )
        use_case = RegistrarDocumento(
            documents=documents,
            audit=InMemoryAudit(),
            maximum_bytes=MAX_BYTES,
        )

        with pytest.raises(ConflictError) as error:
            await use_case.execute(_registration(), _context("documents.analyze"))

        assert error.value.http_status == 409

    async def test_existing_duplicate_includes_its_identifier(self) -> None:
        """When a duplicate is found, the response references it."""
        documents = InMemoryDocuments()
        documents.duplicate = DOCUMENT_ID
        documents.create_error = ConflictError("duplicate key value violates unique constraint")
        use_case = RegistrarDocumento(
            documents=documents,
            audit=InMemoryAudit(),
            maximum_bytes=MAX_BYTES,
        )

        with pytest.raises(DuplicateDocumentError) as error:
            await use_case.execute(_registration(), _context("documents.analyze"))

        assert error.value.http_status == 409
        assert error.value.existing_document_id == str(DOCUMENT_ID)

    async def test_postgrest_409_reaches_use_case_as_409(self) -> None:
        """The real repository against the real HTTP transport.

        There is no repository double: the `INSERT` is sent for real, and
        PostgREST responds with 409 and the uniqueness error code. The use case
        must receive a conflict, not an unexpected error.
        """

        def _handler(request: httpx.Request) -> httpx.Response:
            if request.method == "POST":
                return httpx.Response(
                    409,
                    json={
                        "code": "23505",
                        "message": (
                            'duplicate key value violates unique constraint "documentos_hash_unico"'
                        ),
                    },
                )
            return httpx.Response(200, json=[])

        http = httpx.AsyncClient(
            base_url=URL,
            headers={"apikey": "pub"},
            transport=httpx.MockTransport(_handler),
        )
        use_case = RegistrarDocumento(
            documents=DocumentoRepositorySupabase(DataClient(http=http, token="el-jwt")),
            audit=InMemoryAudit(),
            maximum_bytes=MAX_BYTES,
        )

        with pytest.raises(ConflictError) as error:
            await use_case.execute(_registration(), _context("documents.analyze"))

        assert error.value.http_status == 409
        assert error.value.code == "conflict"


class TestPendingUploadRetry:
    async def test_repaired_pdf_updates_metadata_without_touching_analysis(self) -> None:
        original = _document()
        documents = InMemoryDocuments(original)
        use_case = VerificarReintentoDocumento(documents)

        result = await use_case.execute(
            DOCUMENT_ID, "repaired.pdf", "b" * 64, 2, 512,
            "application/pdf", _context("documents.analyze"),
        )

        assert result.actualizado is True
        assert documents.document is not None
        assert documents.document.id == original.id
        assert documents.document.hash_sha256 == "b" * 64
        assert documents.document.file_name == "repaired.pdf"
        assert documents.document.total_pages == 2
        assert documents.document.size_bytes == 512
        assert documents.document.storage_path is None

    async def test_archived_document_cannot_have_retry_metadata_replaced(self) -> None:
        archived = _document(storage_path="org/user/document.pdf")
        documents = InMemoryDocuments(archived)
        use_case = VerificarReintentoDocumento(documents)

        with pytest.raises(ConflictError):
            await use_case.execute(
                DOCUMENT_ID, "repaired.pdf", "b" * 64, 2, 512,
                "application/pdf", _context("documents.analyze"),
            )

        assert documents.document == archived

    async def test_retry_hash_registered_on_another_document_is_rejected(self) -> None:
        documents = InMemoryDocuments(_document())
        documents.duplicate = uuid4()
        use_case = VerificarReintentoDocumento(documents)

        with pytest.raises(DuplicateDocumentError):
            await use_case.execute(
                DOCUMENT_ID, "repaired.pdf", "b" * 64, 2, 512,
                "application/pdf", _context("documents.analyze"),
            )

        assert documents.document == _document()

    async def test_retry_cannot_replace_a_pending_document_that_has_an_analysis(self) -> None:
        documents = InMemoryDocuments(_document())
        documents.analysis_exists = True
        use_case = VerificarReintentoDocumento(documents)

        with pytest.raises(ConflictError, match="analysis"):
            await use_case.execute(
                DOCUMENT_ID, "repaired.pdf", "b" * 64, 2, 512,
                "application/pdf", _context("documents.analyze"),
            )

        assert documents.document == _document()


class TestFileConfirmation:
    """D2: confirmation is idempotent and does not report unwritten data."""

    async def test_already_archived_document_is_not_rewritten(self) -> None:
        """Already archived: return the state without writing or auditing again."""
        path = f"{ORGANIZATION_ID}/{USER_ID}/{DOCUMENT_ID}.pdf"
        documents = InMemoryDocuments(_document(storage_path=path))
        storage = InMemoryStorage()
        audit = InMemoryAudit()
        use_case = ConfirmarArchivoDocumento(
            documents=documents,
            archivos=storage,
            audit=audit,
        )

        result = await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert result.ruta == path
        assert documents.confirmations == []
        assert storage.metadata_calls == []
        assert audit.events == []

    async def test_unsaved_write_is_not_reported_as_archived(self) -> None:
        """A `PATCH` that affects no rows is not an archive; it is a conflict."""
        documents = InMemoryDocuments(_document(), persists=False)
        use_case = ConfirmarArchivoDocumento(
            documents=documents,
            archivos=InMemoryStorage(),
            audit=InMemoryAudit(),
        )

        with pytest.raises(ConflictError) as error:
            await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert error.value.http_status == 409

    async def test_disappearing_document_is_not_reported_as_archived(self) -> None:
        """Concurrent deletion: the document no longer exists (404)."""
        documents = InMemoryDocuments(_document(), disappears_on_confirmation=True)
        use_case = ConfirmarArchivoDocumento(
            documents=documents,
            archivos=InMemoryStorage(),
            audit=InMemoryAudit(),
        )

        with pytest.raises(NotFoundError) as error:
            await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert error.value.http_status == 404


class TestClientFilename:
    """CE-01 and CA-11: the client filename is metadata, never an object name."""

    async def test_hostile_filename_is_sanitized_when_saved(self) -> None:
        """`../../etc/passwd.pdf` leaves no separators or `..` in the row."""
        documents = InMemoryDocuments()
        use_case = RegistrarDocumento(
            documents=documents,
            audit=InMemoryAudit(),
            maximum_bytes=MAX_BYTES,
        )

        await use_case.execute(
            _registration(name="../../etc/passwd.pdf"),
            _context("documents.analyze"),
        )

        name = documents.created[0].file_name
        assert "/" not in name
        assert "\\" not in name
        assert ".." not in name
        assert name == "etcpasswd.pdf"

    async def test_client_filename_is_not_used_as_object_name(self) -> None:
        """The object is named `{document_id}.pdf`, using the document UUID."""
        documents = InMemoryDocuments()
        use_case = RegistrarDocumento(
            documents=documents,
            audit=InMemoryAudit(),
            maximum_bytes=MAX_BYTES,
        )

        result = await use_case.execute(
            _registration(name="../../etc/passwd.pdf"),
            _context("documents.analyze"),
        )

        assert result.ruta == f"{ORGANIZATION_ID}/{USER_ID}/{result.document_id}.pdf"
        assert "passwd" not in result.ruta


# -----------------------------------------------------------------------------
# Comparison with the previous analysis (HU-10, CA-07)
#
# Analysis registration returns the comparison: which risks persist, are new,
# or have disappeared, and how many template fields were detected in each
# analysis. It is **informational**: it warns but does not block or revert.
# -----------------------------------------------------------------------------

TEMPLATE_ID = UUID("e91a0000-0000-4000-8000-000000000003")
ANALYSIS_ID = UUID("b21a0000-0000-4000-8000-000000000004")

# Active template: its schema defines the risk fields counted by the comparison
# (PP-13 remains open: the client defines the fields).
SCHEMA = {
    "type": "object",
    "properties": {
        "severidad": {"type": ["string", "null"]},
        "categoria": {"type": ["string", "null"]},
    },
    "required": [],
    "additionalProperties": False,
}


class InMemoryTemplates:
    """In-memory template port."""

    def __init__(self, templates: list[PlantillaExtraccion] | None = None) -> None:
        self.templates = templates if templates is not None else [_template()]

    async def listar_activas(self) -> list[PlantillaExtraccion]:
        return self.templates

    async def listar_visibles(self) -> list[PlantillaExtraccion]:
        return self.templates

    async def obtener_por_id(self, template_id: UUID) -> PlantillaExtraccion | None:
        return next((row for row in self.templates if row.id == template_id), None)


class InMemoryConfiguration:
    """In-memory model-configuration port with no rows."""

    async def obtener_por_usuario(self, user_id: UUID) -> None:
        return None

    async def obtener_por_organizacion(self, organization_id: UUID) -> None:
        return None


class InMemoryAnalyses:
    """In-memory analysis port that records persisted analyses."""

    def __init__(self) -> None:
        self.saved: list[AnalisisAPersistir] = []

    async def save(self, analysis: AnalisisAPersistir) -> UUID:
        self.saved.append(analysis)
        return ANALYSIS_ID


class InMemoryAnalysisQuery:
    """In-memory analysis-query port (HU-10, CA-07).

    The use case reads the current analysis **before** saving the new one: the
    current analysis is the comparison's "previous" result.
    """

    def __init__(self, current: AnalisisVigente | None = None) -> None:
        self.current = current
        self.reads = 0

    async def get_current_analysis(self, document_id: UUID) -> AnalisisVigente | None:
        self.reads += 1
        return self.current

    async def get_previous_analysis(self, document_id: UUID) -> AnalisisVigente | None:
        return None


def _template(version: int = 2) -> PlantillaExtraccion:
    """The organization's active template."""
    return PlantillaExtraccion(
        id=TEMPLATE_ID,
        organization_id=ORGANIZATION_ID,
        name="Generic analysis",
        version=version,
        instruccion="Extract verifiable risks from the document.",
        esquema=SCHEMA,
    )


def _risk(key: str = "r-1", **data: Any) -> dict[str, Any]:
    """A risk that conforms to the result contract."""
    risk: dict[str, Any] = {
        "clave": key,
        "titulo": "Unencrypted credential handling",
        "descripcion": "Credentials appear in plain text.",
        "datos": dict(data),
        "evidencia": {"paginas": [2], "cita": "The keys appear in plain text."},
        "confianza": "alta",
    }
    return risk


def _chunks(risks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The two default chunks (3 pages, 1-page overlap)."""
    return [
        {
            "indice": 0,
            "pagina_inicio": 1,
            "pagina_fin": 3,
            "resumen": "The first chunk discusses access.",
            "datos_estructurados": risks,
        },
        {
            "indice": 1,
            "pagina_inicio": 3,
            "pagina_fin": 5,
            "resumen": "The second chunk concludes the document.",
            "datos_estructurados": [],
        },
    ]


def _analysis_command(risks: list[dict[str, Any]]) -> RegistrarAnalisisCommand:
    """The browser result in its persisted shape."""
    return RegistrarAnalisisCommand(
        document_id=DOCUMENT_ID,
        plantilla_id=TEMPLATE_ID,
        plantilla_version=2,
        summary_ejecutivo="The document exposes credentials in plain text.",
        risks=risks,
        chunks=_chunks(risks),
    )


def _registration_case(
    query: InMemoryAnalysisQuery,
    analysis: InMemoryAnalyses,
) -> RegistrarAnalisis:
    """The registration use case with in-memory ports."""
    return RegistrarAnalisis(
        documents=InMemoryDocuments(
            _document(total_pages=5, storage_path="org/user/document.pdf"),
        ),
        templates=InMemoryTemplates(),
        configuration=InMemoryConfiguration(),
        analysis=analysis,
        consulta=query,
        audit=InMemoryAudit(),
    )


class TestComparisonInResponse:
    """CA-07: the registration response reports the comparison result."""

    async def test_response_includes_comparison_with_previous_analysis(self) -> None:
        """The previous analysis detected more fields, so the response warns."""
        previous = AnalisisVigente(
            id=ANALYSIS_ID,
            document_id=DOCUMENT_ID,
            plantilla_id=TEMPLATE_ID,
            plantilla_version=1,
            risks=[_risk("r-a", severidad="Alta", categoria="Seguridad")],
        )
        query = InMemoryAnalysisQuery(previous)
        analysis = InMemoryAnalyses()
        use_case = _registration_case(query, analysis)

        result = await use_case.execute(
            _analysis_command([_risk("r-a", severidad="Baja")]),
            _context("documents.analyze"),
        )

        assert result.comparacion is not None
        comparacion = result.comparacion
        assert comparacion.campos_detectados_anterior == 2
        assert comparacion.campos_detectados_actual == 1
        assert comparacion.campos_perdidos == 1
        assert comparacion.aviso is not None
        assert "1 fewer fields" in comparacion.aviso
        assert [risk.key for risk in comparacion.persisten] == ["r-a"]
        assert comparacion.persisten[0].datos_cambiaron is True
        assert comparacion.plantillas_distintas is True
        assert comparacion.advertencia_plantilla is not None

    async def test_no_previous_analysis_means_no_comparison(self) -> None:
        """A document's first analysis has nothing to compare against."""
        query = InMemoryAnalysisQuery(None)
        use_case = _registration_case(query, InMemoryAnalyses())

        result = await use_case.execute(
            _analysis_command([_risk("r-a", severidad="Alta")]),
            _context("documents.analyze"),
        )

        assert result.comparacion is None
        assert query.reads == 1
