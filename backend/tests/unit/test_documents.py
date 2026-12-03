"""Document use cases: permission, duplicates, storage, and filenames (HU-06).

These tests cover the use case's **decisions**: which permission it requires,
what it writes, and what it returns. Ports use in-memory doubles that count
calls, because a test that only checks the result cannot distinguish
"storage was not called" from "storage was called and ignored".

| Test | Covers |
|---|---|
| `test_sin_el_permiso_no_se_firma_la_url` | CA-09 |
| `test_sin_el_permiso_no_se_consulta_el_documento` | CA-09, ADR-30 |
| `test_el_conflicto_de_unicidad_es_409` | CE-08, D1 |
| `test_el_duplicado_existente_trae_su_identificador` | CA-05, SP-03 |
| `test_un_documento_ya_archivado_no_se_reescribe` | CA-10, D2 |
| `test_si_la_escritura_no_queda_no_se_reporta_archivado` | D2 |
| `test_si_el_documento_desaparece_no_se_reporta_archivado` | D2 |
| `test_el_nombre_hostil_se_guarda_saneado` | CE-01, D11 |
| `test_el_nombre_del_cliente_no_es_el_nombre_del_objeto` | CE-01, CA-11 |
| `test_la_respuesta_trae_la_comparacion_con_el_analisis_anterior` | CA-07, CA-12 |
| `test_sin_analisis_anterior_no_hay_comparacion` | CA-07 |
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
from app.domain.ports.documents import AnalisisAPersistir
from app.domain.ports.reanalysis import AnalisisVigente
from app.domain.ports.templates import PlantillaExtraccion
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

URL = "https://ejemplo.supabase.co/rest/v1/"
USUARIO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZACION_ID = UUID("c41a0000-0000-4000-8000-000000000001")
DOCUMENTO_ID = UUID("d81a0000-0000-4000-8000-000000000002")
MAXIMO_BYTES = 50 * 1024 * 1024


class ArchivoEnMemoria:
    """In-memory storage port that counts calls."""

    def __init__(self, size: int = 256, mime_type: str = "application/pdf") -> None:
        self._tamano = size
        self._tipo = mime_type
        self.metadatos_llamadas: list[str] = []
        self.firmas_llamadas: list[tuple[str, int]] = []

    async def metadata(self, path: str) -> tuple[int, str]:
        self.metadatos_llamadas.append(path)
        return self._tamano, self._tipo

    async def download_url(self, path: str, expira_en: int) -> str:
        self.firmas_llamadas.append((path, expira_en))
        return f"https://ejemplo.supabase.co/storage/v1/object/sign/documentos/{path}"


class DocumentoEnMemoria:
    """In-memory document port."""

    def __init__(
        self,
        document: Document | None = None,
        persiste: bool = True,
        desaparece_al_confirmar: bool = False,
    ) -> None:
        self.document = document
        self.persiste = persiste
        self.desaparece_al_confirmar = desaparece_al_confirmar
        self.creados: list[Document] = []
        self.confirmaciones: list[str] = []
        self.lecturas: list[UUID] = []
        self.duplicado: UUID | None = None
        self.tiene_analisis = False
        self.error_al_crear: Exception | None = None

    async def find_duplicate(self, user_id: UUID, hash_sha256: str) -> UUID | None:
        return self.duplicado

    async def create(self, document: Document) -> None:
        if self.error_al_crear is not None:
            raise self.error_al_crear
        self.creados.append(document)
        self.document = document

    async def get(self, user_id: UUID, documento_id: UUID) -> Document | None:
        self.lecturas.append(documento_id)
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
        return self.tiene_analisis

    async def confirm_file(
        self,
        user_id: UUID,
        documento_id: UUID,
        path: str,
        size_bytes: int,
        tipo_mime: str,
    ) -> None:
        self.confirmaciones.append(path)
        if self.desaparece_al_confirmar:
            self.document = None
            return
        if self.persiste and self.document is not None:
            self.document = replace(
                self.document,
                storage_path=path,
                size_bytes=size_bytes,
                mime_type=tipo_mime,
                archived_at=datetime.now(UTC),
            )


class AuditoriaEnMemoria:
    """In-memory audit-log port."""

    def __init__(self) -> None:
        self.eventos: list[EventoAuditoria] = []

    async def register(self, evento: EventoAuditoria) -> None:
        self.eventos.append(evento)


def _documento(**changes: object) -> Document:
    """A registered document that has not been archived."""
    base: dict[str, object] = {
        "id": DOCUMENTO_ID,
        "user_id": USUARIO_ID,
        "organization_id": ORGANIZACION_ID,
        "file_name": "report.pdf",
        "hash_sha256": "a" * 64,
        "total_pages": 1,
        "size_bytes": 256,
    }
    base.update(changes)
    return Document(**base)  # type: ignore[arg-type]


def _contexto(*permissions: str) -> AuditContext:
    """The actor's context with the supplied permissions."""
    return AuditContext(
        user_id=USUARIO_ID,
        name="Ana Prueba",
        organization_id=ORGANIZACION_ID,
        permissions=Permissions(permissions),
    )


def _registro(name: str = "report.pdf", hash_sha256: str = "a" * 64) -> RegistroDocumentoCommand:
    return RegistroDocumentoCommand(
        file_name=name,
        hash_sha256=hash_sha256,
        total_paginas=1,
        size_bytes=256,
        tipo_mime="application/pdf",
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
        archivos = ArchivoEnMemoria()
        documents = DocumentoEnMemoria(_documento())
        caso = DescargarArchivoDocumento(
            documents=documents,
            archivos=archivos,
            audit=AuditoriaEnMemoria(),
        )

        with pytest.raises(ForbiddenError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert excepcion.value.http_status == 403
        assert excepcion.value.code == "forbidden"
        assert archivos.firmas_llamadas == []

    async def test_document_is_not_queried_without_permission(self) -> None:
        """ADR-30 order: check the permission first, then query the row."""
        documents = DocumentoEnMemoria(_documento())
        caso = DescargarArchivoDocumento(
            documents=documents,
            archivos=ArchivoEnMemoria(),
            audit=AuditoriaEnMemoria(),
        )

        with pytest.raises(ForbiddenError):
            await caso.execute(DOCUMENTO_ID, _contexto("documents.view"))

        assert documents.lecturas == []


class TestDuplicateRace:
    """CE-08: concurrent registrations of the same hash return 409, not 500."""

    async def test_unique_constraint_conflict_is_409(self) -> None:
        """The unique index rejects the second registration as a conflict."""
        documents = DocumentoEnMemoria()
        documents.error_al_crear = ConflictError(
            'duplicate key value violates unique constraint "documentos_hash_unico"',
        )
        caso = RegistrarDocumento(
            documents=documents,
            audit=AuditoriaEnMemoria(),
            maximum_bytes=MAXIMO_BYTES,
        )

        with pytest.raises(ConflictError) as excepcion:
            await caso.execute(_registro(), _contexto("documents.analyze"))

        assert excepcion.value.http_status == 409

    async def test_existing_duplicate_includes_its_identifier(self) -> None:
        """When a duplicate is found, the response references it."""
        documents = DocumentoEnMemoria()
        documents.duplicado = DOCUMENTO_ID
        documents.error_al_crear = ConflictError("duplicate key value violates unique constraint")
        caso = RegistrarDocumento(
            documents=documents,
            audit=AuditoriaEnMemoria(),
            maximum_bytes=MAXIMO_BYTES,
        )

        with pytest.raises(DuplicateDocumentError) as excepcion:
            await caso.execute(_registro(), _contexto("documents.analyze"))

        assert excepcion.value.http_status == 409
        assert excepcion.value.existing_document_id == str(DOCUMENTO_ID)

    async def test_postgrest_409_reaches_use_case_as_409(self) -> None:
        """The real repository against the real HTTP transport.

        There is no repository double: the `INSERT` is sent for real, and
        PostgREST responds with 409 and the uniqueness error code. The use case
        must receive a conflict, not an unexpected error.
        """

        def _manejador(peticion: httpx.Request) -> httpx.Response:
            if peticion.method == "POST":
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
            transport=httpx.MockTransport(_manejador),
        )
        caso = RegistrarDocumento(
            documents=DocumentoRepositorySupabase(DataClient(http=http, token="el-jwt")),
            audit=AuditoriaEnMemoria(),
            maximum_bytes=MAXIMO_BYTES,
        )

        with pytest.raises(ConflictError) as excepcion:
            await caso.execute(_registro(), _contexto("documents.analyze"))

        assert excepcion.value.http_status == 409
        assert excepcion.value.code == "conflict"


class TestPendingUploadRetry:
    async def test_repaired_pdf_updates_metadata_without_touching_analysis(self) -> None:
        original = _documento()
        documents = DocumentoEnMemoria(original)
        caso = VerificarReintentoDocumento(documents)

        result = await caso.execute(
            DOCUMENTO_ID, "repaired.pdf", "b" * 64, 2, 512,
            "application/pdf", _contexto("documents.analyze"),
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
        archived = _documento(storage_path="org/user/document.pdf")
        documents = DocumentoEnMemoria(archived)
        caso = VerificarReintentoDocumento(documents)

        with pytest.raises(ConflictError):
            await caso.execute(
                DOCUMENTO_ID, "repaired.pdf", "b" * 64, 2, 512,
                "application/pdf", _contexto("documents.analyze"),
            )

        assert documents.document == archived

    async def test_retry_hash_registered_on_another_document_is_rejected(self) -> None:
        documents = DocumentoEnMemoria(_documento())
        documents.duplicado = uuid4()
        caso = VerificarReintentoDocumento(documents)

        with pytest.raises(DuplicateDocumentError):
            await caso.execute(
                DOCUMENTO_ID, "repaired.pdf", "b" * 64, 2, 512,
                "application/pdf", _contexto("documents.analyze"),
            )

        assert documents.document == _documento()

    async def test_retry_cannot_replace_a_pending_document_that_has_an_analysis(self) -> None:
        documents = DocumentoEnMemoria(_documento())
        documents.tiene_analisis = True
        caso = VerificarReintentoDocumento(documents)

        with pytest.raises(ConflictError, match="analysis"):
            await caso.execute(
                DOCUMENTO_ID, "repaired.pdf", "b" * 64, 2, 512,
                "application/pdf", _contexto("documents.analyze"),
            )

        assert documents.document == _documento()


class TestFileConfirmation:
    """D2: confirmation is idempotent and does not report unwritten data."""

    async def test_already_archived_document_is_not_rewritten(self) -> None:
        """Already archived: return the state without writing or auditing again."""
        path = f"{ORGANIZACION_ID}/{USUARIO_ID}/{DOCUMENTO_ID}.pdf"
        documents = DocumentoEnMemoria(_documento(storage_path=path))
        archivos = ArchivoEnMemoria()
        audit = AuditoriaEnMemoria()
        caso = ConfirmarArchivoDocumento(
            documents=documents,
            archivos=archivos,
            audit=audit,
        )

        result = await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert result.path == path
        assert documents.confirmaciones == []
        assert archivos.metadatos_llamadas == []
        assert audit.eventos == []

    async def test_unsaved_write_is_not_reported_as_archived(self) -> None:
        """A `PATCH` that affects no rows is not an archive; it is a conflict."""
        documents = DocumentoEnMemoria(_documento(), persiste=False)
        caso = ConfirmarArchivoDocumento(
            documents=documents,
            archivos=ArchivoEnMemoria(),
            audit=AuditoriaEnMemoria(),
        )

        with pytest.raises(ConflictError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert excepcion.value.http_status == 409

    async def test_disappearing_document_is_not_reported_as_archived(self) -> None:
        """Concurrent deletion: the document no longer exists (404)."""
        documents = DocumentoEnMemoria(_documento(), desaparece_al_confirmar=True)
        caso = ConfirmarArchivoDocumento(
            documents=documents,
            archivos=ArchivoEnMemoria(),
            audit=AuditoriaEnMemoria(),
        )

        with pytest.raises(NotFoundError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert excepcion.value.http_status == 404


class TestClientFilename:
    """CE-01 and CA-11: the client filename is metadata, never an object name."""

    async def test_hostile_filename_is_sanitized_when_saved(self) -> None:
        """`../../etc/passwd.pdf` leaves no separators or `..` in the row."""
        documents = DocumentoEnMemoria()
        caso = RegistrarDocumento(
            documents=documents,
            audit=AuditoriaEnMemoria(),
            maximum_bytes=MAXIMO_BYTES,
        )

        await caso.execute(
            _registro(name="../../etc/passwd.pdf"),
            _contexto("documents.analyze"),
        )

        name = documents.creados[0].file_name
        assert "/" not in name
        assert "\\" not in name
        assert ".." not in name
        assert name == "etcpasswd.pdf"

    async def test_client_filename_is_not_used_as_object_name(self) -> None:
        """The object is named `{documento_id}.pdf`, using the document UUID."""
        documents = DocumentoEnMemoria()
        caso = RegistrarDocumento(
            documents=documents,
            audit=AuditoriaEnMemoria(),
            maximum_bytes=MAXIMO_BYTES,
        )

        result = await caso.execute(
            _registro(name="../../etc/passwd.pdf"),
            _contexto("documents.analyze"),
        )

        assert result.path == f"{ORGANIZACION_ID}/{USUARIO_ID}/{result.documento_id}.pdf"
        assert "passwd" not in result.path


# -----------------------------------------------------------------------------
# Comparison with the previous analysis (HU-10, CA-07)
#
# Analysis registration returns the comparison: which risks persist, are new,
# or have disappeared, and how many template fields were detected in each
# analysis. It is **informational**: it warns but does not block or revert.
# -----------------------------------------------------------------------------

PLANTILLA_ID = UUID("e91a0000-0000-4000-8000-000000000003")
ANALISIS_ID = UUID("b21a0000-0000-4000-8000-000000000004")

# Active template: its schema defines the risk fields counted by the comparison
# (PP-13 remains open: the client defines the fields).
ESQUEMA = {
    "type": "object",
    "properties": {
        "severidad": {"type": ["string", "null"]},
        "categoria": {"type": ["string", "null"]},
    },
    "required": [],
    "additionalProperties": False,
}


class PlantillasEnMemoria:
    """In-memory template port."""

    def __init__(self, templates: list[PlantillaExtraccion] | None = None) -> None:
        self.templates = templates if templates is not None else [_plantilla()]

    async def listar_activas(self) -> list[PlantillaExtraccion]:
        return self.templates

    async def listar_visibles(self) -> list[PlantillaExtraccion]:
        return self.templates

    async def obtener_por_id(self, plantilla_id: UUID) -> PlantillaExtraccion | None:
        return next((row for row in self.templates if row.id == plantilla_id), None)


class ConfiguracionEnMemoria:
    """In-memory model-configuration port with no rows."""

    async def obtener_por_usuario(self, user_id: UUID) -> None:
        return None

    async def obtener_por_organizacion(self, organization_id: UUID) -> None:
        return None


class AnalisisEnMemoria:
    """In-memory analysis port that records persisted analyses."""

    def __init__(self) -> None:
        self.guardados: list[AnalisisAPersistir] = []

    async def save(self, analysis: AnalisisAPersistir) -> UUID:
        self.guardados.append(analysis)
        return ANALISIS_ID


class AnalisisConsultaEnMemoria:
    """In-memory analysis-query port (HU-10, CA-07).

    The use case reads the current analysis **before** saving the new one: the
    current analysis is the comparison's "previous" result.
    """

    def __init__(self, vigente: AnalisisVigente | None = None) -> None:
        self.vigente = vigente
        self.lecturas = 0

    async def get_current_analysis(self, documento_id: UUID) -> AnalisisVigente | None:
        self.lecturas += 1
        return self.vigente

    async def get_previous_analysis(self, documento_id: UUID) -> AnalisisVigente | None:
        return None


def _plantilla(version: int = 2) -> PlantillaExtraccion:
    """The organization's active template."""
    return PlantillaExtraccion(
        id=PLANTILLA_ID,
        organization_id=ORGANIZACION_ID,
        name="Generic analysis",
        version=version,
        instruccion="Extract verifiable risks from the document.",
        esquema=ESQUEMA,
    )


def _riesgo(clave: str = "r-1", **data: Any) -> dict[str, Any]:
    """A risk that conforms to the result contract."""
    risk: dict[str, Any] = {
        "clave": clave,
        "titulo": "Unencrypted credential handling",
        "descripcion": "Credentials appear in plain text.",
        "datos": dict(data),
        "evidencia": {"paginas": [2], "cita": "The keys appear in plain text."},
        "confianza": "alta",
    }
    return risk


def _bloques(risks: list[dict[str, Any]]) -> list[dict[str, Any]]:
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


def _comando_analisis(risks: list[dict[str, Any]]) -> RegistrarAnalisisCommand:
    """The browser result in its persisted shape."""
    return RegistrarAnalisisCommand(
        documento_id=DOCUMENTO_ID,
        plantilla_id=PLANTILLA_ID,
        plantilla_version=2,
        resumen_ejecutivo="The document exposes credentials in plain text.",
        risks=risks,
        chunks=_bloques(risks),
    )


def _caso_registro(
    consulta: AnalisisConsultaEnMemoria,
    analysis: AnalisisEnMemoria,
) -> RegistrarAnalisis:
    """The registration use case with in-memory ports."""
    return RegistrarAnalisis(
        documents=DocumentoEnMemoria(
            _documento(total_pages=5, storage_path="org/user/document.pdf"),
        ),
        templates=PlantillasEnMemoria(),
        configuration=ConfiguracionEnMemoria(),
        analysis=analysis,
        consulta=consulta,
        audit=AuditoriaEnMemoria(),
    )


class TestComparisonInResponse:
    """CA-07: the registration response reports the comparison result."""

    async def test_response_includes_comparison_with_previous_analysis(self) -> None:
        """The previous analysis detected more fields, so the response warns."""
        previous = AnalisisVigente(
            id=ANALISIS_ID,
            documento_id=DOCUMENTO_ID,
            plantilla_id=PLANTILLA_ID,
            plantilla_version=1,
            risks=[_riesgo("r-a", severidad="Alta", categoria="Seguridad")],
        )
        consulta = AnalisisConsultaEnMemoria(previous)
        analysis = AnalisisEnMemoria()
        caso = _caso_registro(consulta, analysis)

        result = await caso.execute(
            _comando_analisis([_riesgo("r-a", severidad="Baja")]),
            _contexto("documents.analyze"),
        )

        assert result.comparacion is not None
        comparacion = result.comparacion
        assert comparacion.campos_detectados_anterior == 2
        assert comparacion.campos_detectados_actual == 1
        assert comparacion.campos_perdidos == 1
        assert comparacion.aviso is not None
        assert "1 fewer fields" in comparacion.aviso
        assert [risk.clave for risk in comparacion.persisten] == ["r-a"]
        assert comparacion.persisten[0].datos_cambiaron is True
        assert comparacion.plantillas_distintas is True
        assert comparacion.advertencia_plantilla is not None

    async def test_no_previous_analysis_means_no_comparison(self) -> None:
        """A document's first analysis has nothing to compare against."""
        consulta = AnalisisConsultaEnMemoria(None)
        caso = _caso_registro(consulta, AnalisisEnMemoria())

        result = await caso.execute(
            _comando_analisis([_riesgo("r-a", severidad="Alta")]),
            _contexto("documents.analyze"),
        )

        assert result.comparacion is None
        assert consulta.lecturas == 1
