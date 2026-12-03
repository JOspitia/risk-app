"""Use cases for reanalysis with the current template (HU-10, T2).

Reanalysis creates a **new analysis** with the current template: the previous
result is preserved (CA-02), and the document itself remains unchanged (CA-14).
This module contains three distinct decisions:

1. `OpenReanalysis`: request a reanalysis. Checks permission, document, file,
   state, current template, and whether the template changed before opening a job.
2. `QueryReanalysisStatus`: determine whether reanalysis is available and why not.
   The UI uses this to offer the action (CA-04), independently of result retrieval.
3. `CompareDocumentAnalyses`: compare risks between the current and previous
   analyses (CA-12).

**Permission is checked in the use case** (CA-09, ADR-30), not only in the
router: permission first, resource second. A user without `documentos.analizar`
receives 403 without any data lookup.

**Some checks are intentionally duplicated.** The Postgres function
`abrir_reanalysis` (migration 027) repeats them in the transaction because the
document may change between the read and the write. The use case provides a
clear error; the function provides the guarantee.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.application.audit.context import AuditContext
from app.application.dto.reanalysis import (
    ComparacionAnalisisDTO,
    EstadoReanalisisDTO,
    ReanalisisDTO,
    comparacion_a_dto,
)
from app.application.use_cases.templates import elegir_plantilla_activa
from app.domain.entities.audit import AuditEvent
from app.domain.errors import (
    ActiveTemplateNotFoundError,
    ConflictError,
    DocumentInProgressError,
    DocumentNotArchivedError,
    NotFoundError,
    UnauthenticatedError,
    UnchangedTemplateError,
)
from app.domain.ports.audit import AuditRepository
from app.domain.ports.documents import DocumentoRepository
from app.domain.ports.reanalysis import (
    AnalisisVigente,
    ReanalisisRepository,
)
from app.domain.ports.templates import PlantillaRepository
from app.domain.services.analysis_comparison import ComparableAnalysis, compare_analyses

# Permission required for analysis. It is defined here rather than imported:
# each use case declares its own permission requirement alongside its logic.
PERMISO_ANALIZAR = "documents.analyze"

# States in which a document can be reanalyzed. `error` is also allowed: a
# failed reanalysis leaves the document in `error` and can be retried (SP-08).
ESTADOS_REANALIZABLES = ("completed", "error")


@dataclass(frozen=True)
class OpenReanalysis:
    """Request reanalysis of an archived document.

    Checks follow the order defined by ADR-30 and the user story:

    1. Permission (`documentos.analizar`), before reading anything.
    2. The document, which must belong to the actor (SP-10).
    3. The file; without it, reanalysis is not possible (SP-01).
    4. The state; a document cannot be reanalyzed while already processing (SP-03).
    5. The active template; reanalysis requires one (SP-07).
    6. The previous analysis; reanalysis requires one.
    7. The template must have **changed**; otherwise there is nothing to update (SP-02).
    """

    documents: DocumentoRepository
    templates: PlantillaRepository
    reanalysis: ReanalisisRepository
    audit: AuditRepository

    async def execute(self, document_id: UUID, ctx: AuditContext) -> ReanalisisDTO:
        """Open the reanalysis job and return its identifier."""
        ctx.require(PERMISO_ANALIZAR)
        user_id = _requerir_uuid(ctx.user_id)
        organization_id = _requerir_uuid(ctx.organization_id)

        document = await self.documents.get(user_id, document_id)
        if document is None:
            raise NotFoundError("The document does not exist")
        if document.storage_path is None:
            raise DocumentNotArchivedError()

        # Document state is not part of the document entity; the reanalysis
        # port reads it.
        status = await self.reanalysis.get_document(user_id, document_id)
        if status is None:
            raise NotFoundError("The document does not exist")
        if status.status not in ESTADOS_REANALIZABLES:
            raise DocumentInProgressError()

        # Use the current template for reanalysis, not the one from the
        # original analysis (CA-10).
        template = elegir_plantilla_activa(
            await self.templates.listar_activas(),
            organization_id,
        )
        if template is None:
            raise ActiveTemplateNotFoundError()

        analysis = await self.reanalysis.get_current_analysis(document_id)
        if analysis is None:
            raise ConflictError("The document has no previous analysis to re-analyze")
        if (
            analysis.plantilla_id == template.id
            and analysis.plantilla_version == template.version
        ):
            raise UnchangedTemplateError()

        job = await self.reanalysis.open_job(
            document_id,
            template.id,
            template.version,
        )

        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action="documento.reanalizado",
                entity="documento",
                user_id=ctx.user_id,
                organization_id=ctx.organization_id,
                entidad_id=document_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return ReanalisisDTO(
            trabajo_id=job.id,
            document_id=document_id,
            plantilla_id=template.id,
            plantilla_version=template.version,
        )


@dataclass(frozen=True)
class QueryReanalysisStatus:
    """Whether the document can be reanalyzed and, if not, why (CA-04).

    This is the status the UI reads before **offering** the action. It requires
    the same permission as creation (`documentos.analizar`): status gates the
    reanalysis action, so it must not be returned without permission (ADR-30).

    Unlike creation, this does not raise the 409 error; it returns a `motivo`.

    The document must belong to the actor; otherwise, return 404 (SP-10).
    """

    templates: PlantillaRepository
    reanalysis: ReanalisisRepository

    async def execute(self, document_id: UUID, ctx: AuditContext) -> EstadoReanalisisDTO:
        """Return the document's reanalysis status."""
        ctx.require(PERMISO_ANALIZAR)
        user_id = _requerir_uuid(ctx.user_id)
        organization_id = _requerir_uuid(ctx.organization_id)

        document = await self.reanalysis.get_document(user_id, document_id)
        if document is None:
            raise NotFoundError("The document does not exist")

        template = elegir_plantilla_activa(
            await self.templates.listar_activas(),
            organization_id,
        )
        analysis = await self.reanalysis.get_current_analysis(document_id)

        # Use the same order as creation: the first failing check determines
        # the reason.
        motivo: str | None = None
        if document.ruta_archivo is None:
            motivo = "document_not_archived"
        elif document.status not in ESTADOS_REANALIZABLES:
            motivo = "document_in_progress"
        elif template is None:
            motivo = "active_template_not_found"
        elif analysis is None:
            motivo = "document_without_analysis"
        elif (
            analysis.plantilla_id == template.id
            and analysis.plantilla_version == template.version
        ):
            motivo = "template_unchanged"

        return EstadoReanalisisDTO(
            document_id=document_id,
            se_puede_reanalizar=motivo is None,
            motivo=motivo,
            plantilla_id_activa=template.id if template is not None else None,
            plantilla_version_activa=template.version if template is not None else None,
            plantilla_id_analisis=analysis.plantilla_id if analysis is not None else None,
            plantilla_version_analisis=(
                analysis.plantilla_version if analysis is not None else None
            ),
        )


@dataclass(frozen=True)
class CompareDocumentAnalyses:
    """Compare the document's risks (CA-12).

    Requires the same permission as creation (`documentos.analizar`): the
    comparison is part of reanalysis and displays the document's analysis (ADR-30).

    Returns `None` when there is no previous analysis to compare; this is not an error.

    The document must belong to the actor; otherwise, return 404 (SP-10).
    """

    reanalysis: ReanalisisRepository

    async def execute(
        self, document_id: UUID, ctx: AuditContext
    ) -> ComparacionAnalisisDTO | None:
        """Compare the current and previous analyses."""
        ctx.require(PERMISO_ANALIZAR)
        user_id = _requerir_uuid(ctx.user_id)

        document = await self.reanalysis.get_document(user_id, document_id)
        if document is None:
            raise NotFoundError("The document does not exist")

        vigente = await self.reanalysis.get_current_analysis(document_id)
        if vigente is None:
            return None
        previous = await self.reanalysis.get_previous_analysis(document_id)
        if previous is None:
            return None

        return comparacion_a_dto(
            compare_analyses(_comparable(previous), _comparable(vigente)),
        )


def _comparable(analysis: AnalisisVigente) -> ComparableAnalysis:
    """Convert the port analysis to the format expected by the comparison."""
    return ComparableAnalysis(
        document_id=analysis.document_id,
        plantilla_id=analysis.plantilla_id,
        plantilla_version=analysis.plantilla_version,
        risks=analysis.risks,
    )


def _requerir_uuid(value: UUID | None) -> UUID:
    if value is None:
        raise UnauthenticatedError()
    return value
