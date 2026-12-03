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
router: permission first, resource second. A user without `documents.analyze`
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
    AnalysisComparisonDTO,
    ReanalysisDTO,
    ReanalysisStatusDTO,
    comparison_to_dto,
)
from app.application.use_cases.templates import choose_active_template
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
from app.domain.ports.documents import DocumentRepository
from app.domain.ports.reanalysis import (
    CurrentAnalysis,
    ReanalysisRepository,
)
from app.domain.ports.templates import TemplateRepository
from app.domain.services.analysis_comparison import ComparableAnalysis, compare_analyses

# Permission required for analysis. It is defined here rather than imported:
# each use case declares its own permission requirement alongside its logic.
ANALYZE_PERMISSION = "documents.analyze"

# States in which a document can be reanalyzed. `error` is also allowed: a
# failed reanalysis leaves the document in `error` and can be retried (SP-08).
REANALYZABLE_STATUSES = ("completed", "error")


@dataclass(frozen=True)
class OpenReanalysis:
    """Request reanalysis of an archived document.

    Checks follow the order defined by ADR-30 and the user story:

    1. Permission (`documents.analyze`), before reading anything.
    2. The document, which must belong to the actor (SP-10).
    3. The file; without it, reanalysis is not possible (SP-01).
    4. The state; a document cannot be reanalyzed while already processing (SP-03).
    5. The active template; reanalysis requires one (SP-07).
    6. The previous analysis; reanalysis requires one.
    7. The template must have **changed**; otherwise there is nothing to update (SP-02).
    """

    documents: DocumentRepository
    templates: TemplateRepository
    reanalysis: ReanalysisRepository
    audit: AuditRepository

    async def execute(self, document_id: UUID, ctx: AuditContext) -> ReanalysisDTO:
        """Open the reanalysis job and return its identifier."""
        ctx.require(ANALYZE_PERMISSION)
        user_id = _require_uuid(ctx.user_id)
        organization_id = _require_uuid(ctx.organization_id)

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
        if status.status not in REANALYZABLE_STATUSES:
            raise DocumentInProgressError()

        # Use the current template for reanalysis, not the one from the
        # original analysis (CA-10).
        template = choose_active_template(
            await self.templates.list_active(),
            organization_id,
        )
        if template is None:
            raise ActiveTemplateNotFoundError()

        analysis = await self.reanalysis.get_current_analysis(document_id)
        if analysis is None:
            raise ConflictError("The document has no previous analysis to re-analyze")
        if analysis.template_id == template.id and analysis.template_version == template.version:
            raise UnchangedTemplateError()

        job = await self.reanalysis.open_job(
            document_id,
            template.id,
            template.version,
        )

        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action="document.reanalyzed",
                entity="document",
                user_id=ctx.user_id,
                organization_id=ctx.organization_id,
                entity_id=document_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return ReanalysisDTO(
            job_id=job.id,
            document_id=document_id,
            template_id=template.id,
            template_version=template.version,
        )


@dataclass(frozen=True)
class QueryReanalysisStatus:
    """Whether the document can be reanalyzed and, if not, why (CA-04).

    This is the status the UI reads before **offering** the action. It requires
    the same permission as creation (`documents.analyze`): status gates the
    reanalysis action, so it must not be returned without permission (ADR-30).

    Unlike creation, this does not raise the 409 error; it returns a `reason`.

    The document must belong to the actor; otherwise, return 404 (SP-10).
    """

    templates: TemplateRepository
    reanalysis: ReanalysisRepository

    async def execute(self, document_id: UUID, ctx: AuditContext) -> ReanalysisStatusDTO:
        """Return the document's reanalysis status."""
        ctx.require(ANALYZE_PERMISSION)
        user_id = _require_uuid(ctx.user_id)
        organization_id = _require_uuid(ctx.organization_id)

        document = await self.reanalysis.get_document(user_id, document_id)
        if document is None:
            raise NotFoundError("The document does not exist")

        template = choose_active_template(
            await self.templates.list_active(),
            organization_id,
        )
        analysis = await self.reanalysis.get_current_analysis(document_id)

        # Use the same order as creation: the first failing check determines
        # the reason.
        reason: str | None = None
        if document.file_path is None:
            reason = "document_not_archived"
        elif document.status not in REANALYZABLE_STATUSES:
            reason = "document_in_progress"
        elif template is None:
            reason = "active_template_not_found"
        elif analysis is None:
            reason = "document_without_analysis"
        elif analysis.template_id == template.id and analysis.template_version == template.version:
            reason = "template_unchanged"

        return ReanalysisStatusDTO(
            document_id=document_id,
            can_reanalyze=reason is None,
            reason=reason,
            active_template_id=template.id if template is not None else None,
            active_template_version=template.version if template is not None else None,
            analysis_template_id=analysis.template_id if analysis is not None else None,
            analysis_template_version=(analysis.template_version if analysis is not None else None),
        )


@dataclass(frozen=True)
class CompareDocumentAnalyses:
    """Compare the document's risks (CA-12).

    Requires the same permission as creation (`documents.analyze`): the
    comparison is part of reanalysis and displays the document's analysis (ADR-30).

    Returns `None` when there is no previous analysis to compare; this is not an error.

    The document must belong to the actor; otherwise, return 404 (SP-10).
    """

    reanalysis: ReanalysisRepository

    async def execute(self, document_id: UUID, ctx: AuditContext) -> AnalysisComparisonDTO | None:
        """Compare the current and previous analyses."""
        ctx.require(ANALYZE_PERMISSION)
        user_id = _require_uuid(ctx.user_id)

        document = await self.reanalysis.get_document(user_id, document_id)
        if document is None:
            raise NotFoundError("The document does not exist")

        current = await self.reanalysis.get_current_analysis(document_id)
        if current is None:
            return None
        previous = await self.reanalysis.get_previous_analysis(document_id)
        if previous is None:
            return None

        return comparison_to_dto(
            compare_analyses(_comparable(previous), _comparable(current)),
        )


def _comparable(analysis: CurrentAnalysis) -> ComparableAnalysis:
    """Convert the port analysis to the format expected by the comparison."""
    return ComparableAnalysis(
        document_id=analysis.document_id,
        template_id=analysis.template_id,
        template_version=analysis.template_version,
        risks=analysis.risks,
    )


def _require_uuid(value: UUID | None) -> UUID:
    if value is None:
        raise UnauthenticatedError()
    return value
