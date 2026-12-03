"""Use cases for reanalysis with the current template (HU-10, T2).

This tests each use case's **decisions**: which permission it requires, what
it rejects and with which code, and what it writes. Ports use in-memory doubles
that count calls, because a test that only checks the result cannot distinguish
"queried nothing" from "queried and did not care."

| Test | Covers |
|---|---|
| `test_sin_el_permiso_no_se_consulta_nada` | CA-09, ADR-30 |
| `test_sin_el_permiso_el_estado_no_se_consulta` | CA-09, ADR-30 |
| `test_sin_el_permiso_no_se_compara` | CA-09, ADR-30 |
| `test_el_documento_de_otro_usuario_no_se_reanaliza` | SP-10 |
| `test_un_documento_no_archivado_no_se_reanaliza` | SP-01 |
| `test_un_documento_en_proceso_no_se_reanaliza` | SP-03 |
| `test_un_documento_sin_analisis_no_se_reanaliza` | S5, CA-12 |
| `test_una_plantilla_sin_cambio_no_se_reanaliza` | SP-02, CA-04 |
| `test_sin_plantilla_activa_no_se_reanaliza` | SP-07 |
| `test_el_reanalisis_abre_un_trabajo_suyo` | CA-03, CA-10 |
| `test_el_estado_dice_que_se_puede_reanalizar` | CA-04 |
| `test_el_estado_dice_por_que_no_se_puede_reanalizar` | CA-04, SP-01, SP-03 |
"""

from __future__ import annotations

from uuid import UUID

import pytest

from app.application.audit.context import AuditContext
from app.application.use_cases.reanalysis import (
    CompareDocumentAnalyses,
    OpenReanalysis,
    QueryReanalysisStatus,
)
from app.domain.entities.audit import EventoAuditoria
from app.domain.entities.document import Document
from app.domain.errors import (
    ActiveTemplateNotFoundError,
    ConflictError,
    DocumentInProgressError,
    DocumentNotArchivedError,
    ForbiddenError,
    NotFoundError,
    UnchangedTemplateError,
)
from app.domain.ports.reanalysis import (
    AnalisisVigente,
    DocumentoParaReanalisis,
    TrabajoReanalisis,
)
from app.domain.ports.templates import PlantillaExtraccion
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

USUARIO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZACION_ID = UUID("c41a0000-0000-4000-8000-000000000001")
DOCUMENTO_ID = UUID("d81a0000-0000-4000-8000-000000000002")
PLANTILLA_ID = UUID("e91a0000-0000-4000-8000-000000000003")
ANALISIS_ID = UUID("b21a0000-0000-4000-8000-000000000004")
TRABAJO_ID = UUID("f31a0000-0000-4000-8000-000000000005")
RUTA = f"{ORGANIZACION_ID}/{USUARIO_ID}/{DOCUMENTO_ID}.pdf"


class DocumentoEnMemoria:
    """In-memory document port."""

    def __init__(self, document: Document | None) -> None:
        self.document = document
        self.lecturas: list[UUID] = []

    async def find_duplicate(self, user_id: UUID, hash_sha256: str) -> UUID | None:
        return None

    async def create(self, document: Document) -> None:  # pragma: no cover - no se usa
        return None

    async def get(self, user_id: UUID, documento_id: UUID) -> Document | None:
        self.lecturas.append(documento_id)
        return self.document

    async def confirm_file(
        self,
        user_id: UUID,
        documento_id: UUID,
        path: str,
        size_bytes: int,
        tipo_mime: str,
    ) -> None:  # pragma: no cover - no se usa
        return None


class PlantillasEnMemoria:
    """In-memory template port."""

    def __init__(self, templates: list[PlantillaExtraccion] | None = None) -> None:
        self.templates = templates if templates is not None else [_plantilla()]
        self.lecturas = 0

    async def listar_activas(self) -> list[PlantillaExtraccion]:
        self.lecturas += 1
        return self.templates


class ReanalisisEnMemoria:
    """In-memory reanalysis port. Tracks opened jobs."""

    def __init__(
        self,
        document: DocumentoParaReanalisis | None = None,
        vigente: AnalisisVigente | None = None,
        previous: AnalisisVigente | None = None,
    ) -> None:
        self.documento_actual = document
        self.vigente = vigente
        self.previous = previous
        self.jobs: list[tuple[UUID, UUID, int]] = []
        self.documentos_leidos = 0
        self.analisis_leidos = 0

    async def get_document(
        self, user_id: UUID, documento_id: UUID
    ) -> DocumentoParaReanalisis | None:
        self.documentos_leidos += 1
        return self.documento_actual

    async def get_current_analysis(self, documento_id: UUID) -> AnalisisVigente | None:
        self.analisis_leidos += 1
        return self.vigente

    async def get_previous_analysis(self, documento_id: UUID) -> AnalisisVigente | None:
        self.analisis_leidos += 1
        return self.previous

    async def open_job(
        self, documento_id: UUID, plantilla_id: UUID, plantilla_version: int
    ) -> TrabajoReanalisis:
        self.jobs.append((documento_id, plantilla_id, plantilla_version))
        return TrabajoReanalisis(
            id=TRABAJO_ID,
            documento_id=documento_id,
            type="reanalisis",
            status="en_cola",
        )


class AuditoriaEnMemoria:
    """In-memory audit log port."""

    def __init__(self) -> None:
        self.eventos: list[EventoAuditoria] = []

    async def register(self, evento: EventoAuditoria) -> None:
        self.eventos.append(evento)


def _plantilla(
    version: int = 2, organization_id: UUID | None = ORGANIZACION_ID
) -> PlantillaExtraccion:
    """The organization's active template."""
    return PlantillaExtraccion(
        id=PLANTILLA_ID,
        organization_id=organization_id,
        name="Generic analysis",
        version=version,
        instruccion="Extract verifiable risks from the document.",
        esquema={"type": "object", "properties": {}, "required": []},
    )


def _documento(archivado: bool = True) -> Document:
    """The actor's document, archived or not."""
    return Document(
        id=DOCUMENTO_ID,
        user_id=USUARIO_ID,
        organization_id=ORGANIZACION_ID,
        file_name="report.pdf",
        hash_sha256="a" * 64,
        total_pages=5,
        size_bytes=1024,
        storage_path=RUTA if archivado else None,
    )


def _estado(status: str = "completed", archivado: bool = True) -> DocumentoParaReanalisis:
    """The document as seen by the reanalysis port."""
    return DocumentoParaReanalisis(
        id=DOCUMENTO_ID,
        user_id=USUARIO_ID,
        organization_id=ORGANIZACION_ID,
        status=status,
        ruta_archivo=RUTA if archivado else None,
    )


def _analisis(plantilla_version: int = 1) -> AnalisisVigente:
    """The document's current analysis."""
    return AnalisisVigente(
        id=ANALISIS_ID,
        documento_id=DOCUMENTO_ID,
        plantilla_id=PLANTILLA_ID,
        plantilla_version=plantilla_version,
        risks=[
            {
                "clave": "r-a",
                "titulo": "Unencrypted credential handling",
                "descripcion": "Credentials appear in plain text.",
                "datos": {"severidad": "Alta"},
                "evidencia": {"paginas": [2], "cita": "The keys appear in plain text."},
                "confianza": "alta",
            }
        ],
    )


def _contexto(*permissions: str) -> AuditContext:
    """The actor's context with the granted permissions."""
    return AuditContext(
        user_id=USUARIO_ID,
        name="Ana Prueba",
        organization_id=ORGANIZACION_ID,
        permissions=Permissions(permissions),
    )


def _caso(
    documents: DocumentoEnMemoria,
    templates: PlantillasEnMemoria,
    reanalysis: ReanalisisEnMemoria,
    audit: AuditoriaEnMemoria,
) -> OpenReanalysis:
    """The use case with in-memory ports."""
    return OpenReanalysis(
        documents=documents,
        templates=templates,
        reanalysis=reanalysis,
        audit=audit,
    )


class TestPermissionAndOwnership:
    """CA-09 and SP-10: check the permission before querying the row (ADR-30)."""

    async def test_nothing_is_queried_without_permission(self) -> None:
        """Without `documents.analyze`, neither the document nor template is read."""
        documents = DocumentoEnMemoria(_documento())
        templates = PlantillasEnMemoria()
        reanalysis = ReanalisisEnMemoria(_estado())
        caso = _caso(documents, templates, reanalysis, AuditoriaEnMemoria())

        with pytest.raises(ForbiddenError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.view"))

        assert excepcion.value.http_status == 403
        assert documents.lecturas == []
        assert templates.lecturas == 0
        assert reanalysis.jobs == []

    async def test_another_users_document_is_not_reanalyzed(self) -> None:
        """The document does not belong to the actor: 404, and no job is opened."""
        documents = DocumentoEnMemoria(None)
        reanalysis = ReanalisisEnMemoria(None)
        caso = _caso(documents, PlantillasEnMemoria(), reanalysis, AuditoriaEnMemoria())

        with pytest.raises(NotFoundError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert excepcion.value.http_status == 404
        assert reanalysis.jobs == []


class TestFailurePaths:
    """SP-01, SP-03, SP-07, and SP-02: rejections with their expected codes."""

    async def test_unarchived_document_is_not_reanalyzed(self) -> None:
        """Reanalysis is unavailable without the file in the private bucket (SP-01)."""
        documents = DocumentoEnMemoria(_documento(archivado=False))
        reanalysis = ReanalisisEnMemoria(_estado(archivado=False))
        caso = _caso(documents, PlantillasEnMemoria(), reanalysis, AuditoriaEnMemoria())

        with pytest.raises(DocumentNotArchivedError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert excepcion.value.http_status == 409
        assert excepcion.value.code == "document_not_archived"
        assert reanalysis.jobs == []

    async def test_document_in_progress_is_not_reanalyzed(self) -> None:
        """A document that is already being analyzed cannot be reanalyzed (SP-03)."""
        documents = DocumentoEnMemoria(_documento())
        reanalysis = ReanalisisEnMemoria(_estado(status="en_proceso"))
        caso = _caso(documents, PlantillasEnMemoria(), reanalysis, AuditoriaEnMemoria())

        with pytest.raises(DocumentInProgressError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert excepcion.value.http_status == 409
        assert excepcion.value.code == "document_in_progress"
        assert reanalysis.jobs == []

    async def test_document_without_analysis_is_not_reanalyzed(self) -> None:
        """Without a previous analysis, there is nothing to compare against."""
        documents = DocumentoEnMemoria(_documento())
        reanalysis = ReanalisisEnMemoria(_estado(), vigente=None)
        caso = _caso(documents, PlantillasEnMemoria(), reanalysis, AuditoriaEnMemoria())

        with pytest.raises(ConflictError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert excepcion.value.http_status == 409
        assert reanalysis.jobs == []

    async def test_unchanged_template_does_not_trigger_reanalysis(self) -> None:
        """If the template has not changed, there is nothing to update (SP-02)."""
        documents = DocumentoEnMemoria(_documento())
        # Version 2 is active, and the analysis used version 2.
        reanalysis = ReanalisisEnMemoria(_estado(), vigente=_analisis(plantilla_version=2))
        caso = _caso(
            documents,
            PlantillasEnMemoria([_plantilla(version=2)]),
            reanalysis,
            AuditoriaEnMemoria(),
        )

        with pytest.raises(UnchangedTemplateError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert excepcion.value.http_status == 409
        assert excepcion.value.code == "template_unchanged"
        assert reanalysis.jobs == []

    async def test_missing_active_template_prevents_reanalysis(self) -> None:
        """There is no current template to reanalyze against (SP-07)."""
        documents = DocumentoEnMemoria(_documento())
        reanalysis = ReanalisisEnMemoria(_estado(), vigente=_analisis())
        caso = _caso(
            documents,
            PlantillasEnMemoria([]),
            reanalysis,
            AuditoriaEnMemoria(),
        )

        with pytest.raises(ActiveTemplateNotFoundError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert excepcion.value.http_status == 404
        assert reanalysis.jobs == []


class TestSuccessfulReanalysis:
    """CA-03, CA-10, and CA-12: reanalysis opens another job."""

    async def test_reanalysis_opens_a_job_for_the_document(self) -> None:
        """The job is of type `reanalysis` and uses the current template."""
        documents = DocumentoEnMemoria(_documento())
        templates = PlantillasEnMemoria([_plantilla(version=2)])
        reanalysis = ReanalisisEnMemoria(_estado(), vigente=_analisis(plantilla_version=1))
        audit = AuditoriaEnMemoria()
        caso = _caso(documents, templates, reanalysis, audit)

        result = await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert result.trabajo_id == TRABAJO_ID
        assert result.documento_id == DOCUMENTO_ID
        assert result.plantilla_id == PLANTILLA_ID
        assert result.plantilla_version == 2
        assert reanalysis.jobs == [(DOCUMENTO_ID, PLANTILLA_ID, 2)]

    async def test_reanalysis_is_audited(self) -> None:
        """The audit log records that a document was reanalyzed."""
        documents = DocumentoEnMemoria(_documento())
        templates = PlantillasEnMemoria([_plantilla(version=2)])
        reanalysis = ReanalisisEnMemoria(_estado(), vigente=_analisis(plantilla_version=1))
        audit = AuditoriaEnMemoria()
        caso = _caso(documents, templates, reanalysis, audit)

        await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert [evento.action for evento in audit.eventos] == ["documento.reanalizado"]
        assert audit.eventos[0].entidad_id == DOCUMENTO_ID


class TestReanalysisStatus:
    """CA-04: the status determines whether the UI offers the action."""

    async def test_status_is_not_queried_without_permission(self) -> None:
        """Without `documents.analyze`, the status is not returned (ADR-30)."""
        templates = PlantillasEnMemoria()
        reanalysis = ReanalisisEnMemoria(_estado(), vigente=_analisis(plantilla_version=1))
        caso = QueryReanalysisStatus(templates=templates, reanalysis=reanalysis)

        with pytest.raises(ForbiddenError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.view"))

        assert excepcion.value.http_status == 403
        assert reanalysis.documentos_leidos == 0
        assert reanalysis.analisis_leidos == 0
        assert templates.lecturas == 0

    async def test_status_reports_reanalysis_is_available(self) -> None:
        """Reanalysis can be requested when the template has changed."""
        reanalysis = ReanalisisEnMemoria(_estado(), vigente=_analisis(plantilla_version=1))
        caso = QueryReanalysisStatus(
            templates=PlantillasEnMemoria([_plantilla(version=2)]),
            reanalysis=reanalysis,
        )

        result = await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert result.se_puede_reanalizar is True
        assert result.motivo is None
        assert result.plantilla_id_activa == PLANTILLA_ID
        assert result.plantilla_version_activa == 2
        assert result.plantilla_id_analisis == PLANTILLA_ID
        assert result.plantilla_version_analisis == 1

    async def test_status_explains_why_reanalysis_is_unavailable(self) -> None:
        """Each reason explains what is missing without raising the creation flow's 409."""
        reanalysis = ReanalisisEnMemoria(
            _estado(status="en_proceso"),
            vigente=_analisis(plantilla_version=1),
        )
        caso = QueryReanalysisStatus(
            templates=PlantillasEnMemoria([_plantilla(version=2)]),
            reanalysis=reanalysis,
        )

        result = await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert result.se_puede_reanalizar is False
        assert result.motivo == "document_in_progress"

    async def test_another_users_document_status_is_404(self) -> None:
        """Another user's document is not queried."""
        caso = QueryReanalysisStatus(
            templates=PlantillasEnMemoria(),
            reanalysis=ReanalisisEnMemoria(None),
        )

        with pytest.raises(NotFoundError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert excepcion.value.http_status == 404

    async def test_status_without_analysis_reports_no_analysis(self) -> None:
        """Without a previous analysis, reanalysis is unavailable, and the status says so."""
        reanalysis = ReanalisisEnMemoria(_estado(), vigente=None)
        caso = QueryReanalysisStatus(
            templates=PlantillasEnMemoria([_plantilla(version=2)]),
            reanalysis=reanalysis,
        )

        result = await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert result.se_puede_reanalizar is False
        assert result.motivo == "document_without_analysis"

    async def test_status_with_same_template_reports_no_change(self) -> None:
        """With the same template and version, there is nothing to update."""
        reanalysis = ReanalisisEnMemoria(_estado(), vigente=_analisis(plantilla_version=2))
        caso = QueryReanalysisStatus(
            templates=PlantillasEnMemoria([_plantilla(version=2)]),
            reanalysis=reanalysis,
        )

        result = await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert result.se_puede_reanalizar is False
        assert result.motivo == "template_unchanged"


class TestDocumentComparison:
    """CA-12: compare the document's analyses by risk."""

    async def test_comparison_is_not_performed_without_permission(self) -> None:
        """Without `documents.analyze`, the comparison is not returned (ADR-30)."""
        reanalysis = ReanalisisEnMemoria(_estado(), vigente=_analisis())
        caso = CompareDocumentAnalyses(reanalysis=reanalysis)

        with pytest.raises(ForbiddenError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.view"))

        assert excepcion.value.http_status == 403
        assert reanalysis.documentos_leidos == 0
        assert reanalysis.analisis_leidos == 0

    async def test_comparison_returns_three_groups(self) -> None:
        """Risks are classified as persisting, new, or removed, with field counts."""
        previous = AnalisisVigente(
            id=ANALISIS_ID,
            documento_id=DOCUMENTO_ID,
            plantilla_id=PLANTILLA_ID,
            plantilla_version=1,
            risks=[
                {
                    "clave": "r-a",
                    "titulo": "Credentials",
                    "datos": {"severidad": "Alta"},
                },
                {
                    "clave": "r-d",
                    "titulo": "Personal data",
                    "datos": {"severidad": "Media"},
                },
            ],
        )
        vigente = AnalisisVigente(
            id=ANALISIS_ID,
            documento_id=DOCUMENTO_ID,
            plantilla_id=PLANTILLA_ID,
            plantilla_version=2,
            risks=[
                {
                    "clave": "r-a",
                    "titulo": "Credentials",
                    "datos": {"severidad": "Baja"},
                },
                {
                    "clave": "r-c",
                    "titulo": "Servicios abiertos",
                    "datos": {"severidad": "Baja"},
                },
            ],
        )
        caso = CompareDocumentAnalyses(
            reanalysis=ReanalisisEnMemoria(_estado(), vigente=vigente, previous=previous)
        )

        result = await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert result is not None
        assert [risk.clave for risk in result.persisten] == ["r-a"]
        assert result.persisten[0].datos_cambiaron is True
        assert [risk.clave for risk in result.nuevos] == ["r-c"]
        assert [risk.clave for risk in result.desaparecidos] == ["r-d"]
        assert result.plantillas_distintas is True

    async def test_no_previous_analysis_means_no_comparison(self) -> None:
        """A document without history has nothing to compare against."""
        caso = CompareDocumentAnalyses(
            reanalysis=ReanalisisEnMemoria(_estado(), vigente=_analisis(), previous=None)
        )

        result = await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert result is None

    async def test_another_users_document_is_not_compared(self) -> None:
        """Another user's document returns 404, not an empty comparison."""
        caso = CompareDocumentAnalyses(reanalysis=ReanalisisEnMemoria(None))

        with pytest.raises(NotFoundError) as excepcion:
            await caso.execute(DOCUMENTO_ID, _contexto("documents.analyze"))

        assert excepcion.value.http_status == 404
