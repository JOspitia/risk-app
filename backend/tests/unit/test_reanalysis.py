"""Use cases for reanalysis with the current template (HU-10, T2).

This tests each use case's **decisions**: which permission it requires, what
it rejects and with which code, and what it writes. Ports use in-memory doubles
that count calls, because a test that only checks the result cannot distinguish
"queried nothing" from "queried and did not care."

| Test | Covers |
|---|---|
| `test_nothing_is_queried_without_permission` | CA-09, ADR-30 |
| `test_status_is_not_queried_without_permission` | CA-09, ADR-30 |
| `test_comparison_is_not_performed_without_permission` | CA-09, ADR-30 |
| `test_another_users_document_is_not_reanalyzed` | SP-10 |
| `test_unarchived_document_is_not_reanalyzed` | SP-01 |
| `test_document_in_progress_is_not_reanalyzed` | SP-03 |
| `test_document_without_analysis_is_not_reanalyzed` | S5, CA-12 |
| `test_unchanged_template_does_not_trigger_reanalysis` | SP-02, CA-04 |
| `test_missing_active_template_prevents_reanalysis` | SP-07 |
| `test_reanalysis_opens_a_job_for_the_document` | CA-03, CA-10 |
| `test_status_reports_reanalysis_is_available` | CA-04 |
| `test_status_explains_why_reanalysis_is_unavailable` | CA-04, SP-01, SP-03 |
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
from app.domain.entities.audit import AuditEvent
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
    CurrentAnalysis,
    DocumentForReanalysis,
    ReanalysisJob,
)
from app.domain.ports.templates import ExtractionTemplate
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

USER_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZATION_ID = UUID("c41a0000-0000-4000-8000-000000000001")
DOCUMENT_ID = UUID("d81a0000-0000-4000-8000-000000000002")
TEMPLATE_ID = UUID("e91a0000-0000-4000-8000-000000000003")
ANALYSIS_ID = UUID("b21a0000-0000-4000-8000-000000000004")
JOB_ID = UUID("f31a0000-0000-4000-8000-000000000005")
PATH = f"{ORGANIZATION_ID}/{USER_ID}/{DOCUMENT_ID}.pdf"


class InMemoryDocument:
    """In-memory document port."""

    def __init__(self, document: Document | None) -> None:
        self.document = document
        self.reads: list[UUID] = []

    async def find_duplicate(self, user_id: UUID, hash_sha256: str) -> UUID | None:
        return None

    async def create(self, document: Document) -> None:  # pragma: no cover - not used
        return None

    async def get(self, user_id: UUID, document_id: UUID) -> Document | None:
        self.reads.append(document_id)
        return self.document

    async def confirm_file(
        self,
        user_id: UUID,
        document_id: UUID,
        path: str,
        size_bytes: int,
        mime_type: str,
    ) -> None:  # pragma: no cover - not used
        return None


class InMemoryTemplates:
    """In-memory template port."""

    def __init__(self, templates: list[ExtractionTemplate] | None = None) -> None:
        self.templates = templates if templates is not None else [_template()]
        self.reads = 0

    async def list_active(self) -> list[ExtractionTemplate]:
        self.reads += 1
        return self.templates


class InMemoryReanalysis:
    """In-memory reanalysis port. Tracks opened jobs."""

    def __init__(
        self,
        document: DocumentForReanalysis | None = None,
        current: CurrentAnalysis | None = None,
        previous: CurrentAnalysis | None = None,
    ) -> None:
        self.current_document = document
        self.current = current
        self.previous = previous
        self.jobs: list[tuple[UUID, UUID, int]] = []
        self.documents_read = 0
        self.analyses_read = 0

    async def get_document(self, user_id: UUID, document_id: UUID) -> DocumentForReanalysis | None:
        self.documents_read += 1
        return self.current_document

    async def get_current_analysis(self, document_id: UUID) -> CurrentAnalysis | None:
        self.analyses_read += 1
        return self.current

    async def get_previous_analysis(self, document_id: UUID) -> CurrentAnalysis | None:
        self.analyses_read += 1
        return self.previous

    async def open_job(
        self, document_id: UUID, template_id: UUID, template_version: int
    ) -> ReanalysisJob:
        self.jobs.append((document_id, template_id, template_version))
        return ReanalysisJob(
            id=JOB_ID,
            document_id=document_id,
            type="reanalysis",
            status="queued",
        )


class InMemoryAudit:
    """In-memory audit log port."""

    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    async def record(self, event: AuditEvent) -> None:
        self.events.append(event)


def _template(
    version: int = 2, organization_id: UUID | None = ORGANIZATION_ID
) -> ExtractionTemplate:
    """The organization's active template."""
    return ExtractionTemplate(
        id=TEMPLATE_ID,
        organization_id=organization_id,
        name="Generic analysis",
        version=version,
        instruction="Extract verifiable risks from the document.",
        schema={"type": "object", "properties": {}, "required": []},
    )


def _document(archived: bool = True) -> Document:
    """The actor's document, archived or not."""
    return Document(
        id=DOCUMENT_ID,
        user_id=USER_ID,
        organization_id=ORGANIZATION_ID,
        file_name="report.pdf",
        hash_sha256="a" * 64,
        total_pages=5,
        size_bytes=1024,
        storage_path=PATH if archived else None,
    )


def _state(status: str = "completed", archived: bool = True) -> DocumentForReanalysis:
    """The document as seen by the reanalysis port."""
    return DocumentForReanalysis(
        id=DOCUMENT_ID,
        user_id=USER_ID,
        organization_id=ORGANIZATION_ID,
        status=status,
        file_path=PATH if archived else None,
    )


def _analysis(template_version: int = 1) -> CurrentAnalysis:
    """The document's current analysis."""
    return CurrentAnalysis(
        id=ANALYSIS_ID,
        document_id=DOCUMENT_ID,
        template_id=TEMPLATE_ID,
        template_version=template_version,
        risks=[
            {
                "key": "r-a",
                "title": "Unencrypted credential handling",
                "description": "Credentials appear in plain text.",
                "data": {"severity": "High"},
                "evidence": {"pages": [2], "quote": "The keys appear in plain text."},
                "confidence": "high",
            }
        ],
    )


def _context(*permissions: str) -> AuditContext:
    """The actor's context with the granted permissions."""
    return AuditContext(
        user_id=USER_ID,
        name="Ana Test",
        organization_id=ORGANIZATION_ID,
        permissions=Permissions(permissions),
    )


def _use_case(
    documents: InMemoryDocument,
    templates: InMemoryTemplates,
    reanalysis: InMemoryReanalysis,
    audit: InMemoryAudit,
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
        documents = InMemoryDocument(_document())
        templates = InMemoryTemplates()
        reanalysis = InMemoryReanalysis(_state())
        use_case = _use_case(documents, templates, reanalysis, InMemoryAudit())

        with pytest.raises(ForbiddenError) as exception:
            await use_case.execute(DOCUMENT_ID, _context("documents.view"))

        assert exception.value.http_status == 403
        assert documents.reads == []
        assert templates.reads == 0
        assert reanalysis.jobs == []

    async def test_another_users_document_is_not_reanalyzed(self) -> None:
        """The document does not belong to the actor: 404, and no job is opened."""
        documents = InMemoryDocument(None)
        reanalysis = InMemoryReanalysis(None)
        use_case = _use_case(documents, InMemoryTemplates(), reanalysis, InMemoryAudit())

        with pytest.raises(NotFoundError) as exception:
            await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert exception.value.http_status == 404
        assert reanalysis.jobs == []


class TestFailurePaths:
    """SP-01, SP-03, SP-07, and SP-02: rejections with their expected codes."""

    async def test_unarchived_document_is_not_reanalyzed(self) -> None:
        """Reanalysis is unavailable without the file in the private bucket (SP-01)."""
        documents = InMemoryDocument(_document(archived=False))
        reanalysis = InMemoryReanalysis(_state(archived=False))
        use_case = _use_case(documents, InMemoryTemplates(), reanalysis, InMemoryAudit())

        with pytest.raises(DocumentNotArchivedError) as exception:
            await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert exception.value.http_status == 409
        assert exception.value.code == "document_not_archived"
        assert reanalysis.jobs == []

    async def test_document_in_progress_is_not_reanalyzed(self) -> None:
        """A document that is already being analyzed cannot be reanalyzed (SP-03)."""
        documents = InMemoryDocument(_document())
        reanalysis = InMemoryReanalysis(_state(status="in_progress"))
        use_case = _use_case(documents, InMemoryTemplates(), reanalysis, InMemoryAudit())

        with pytest.raises(DocumentInProgressError) as exception:
            await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert exception.value.http_status == 409
        assert exception.value.code == "document_in_progress"
        assert reanalysis.jobs == []

    async def test_document_without_analysis_is_not_reanalyzed(self) -> None:
        """Without a previous analysis, there is nothing to compare against."""
        documents = InMemoryDocument(_document())
        reanalysis = InMemoryReanalysis(_state(), current=None)
        use_case = _use_case(documents, InMemoryTemplates(), reanalysis, InMemoryAudit())

        with pytest.raises(ConflictError) as exception:
            await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert exception.value.http_status == 409
        assert reanalysis.jobs == []

    async def test_unchanged_template_does_not_trigger_reanalysis(self) -> None:
        """If the template has not changed, there is nothing to update (SP-02)."""
        documents = InMemoryDocument(_document())
        # Version 2 is active, and the analysis used version 2.
        reanalysis = InMemoryReanalysis(_state(), current=_analysis(template_version=2))
        use_case = _use_case(
            documents,
            InMemoryTemplates([_template(version=2)]),
            reanalysis,
            InMemoryAudit(),
        )

        with pytest.raises(UnchangedTemplateError) as exception:
            await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert exception.value.http_status == 409
        assert exception.value.code == "template_unchanged"
        assert reanalysis.jobs == []

    async def test_missing_active_template_prevents_reanalysis(self) -> None:
        """There is no current template to reanalyze against (SP-07)."""
        documents = InMemoryDocument(_document())
        reanalysis = InMemoryReanalysis(_state(), current=_analysis())
        use_case = _use_case(
            documents,
            InMemoryTemplates([]),
            reanalysis,
            InMemoryAudit(),
        )

        with pytest.raises(ActiveTemplateNotFoundError) as exception:
            await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert exception.value.http_status == 404
        assert reanalysis.jobs == []


class TestSuccessfulReanalysis:
    """CA-03, CA-10, and CA-12: reanalysis opens another job."""

    async def test_reanalysis_opens_a_job_for_the_document(self) -> None:
        """The job is of type `reanalysis` and uses the current template."""
        documents = InMemoryDocument(_document())
        templates = InMemoryTemplates([_template(version=2)])
        reanalysis = InMemoryReanalysis(_state(), current=_analysis(template_version=1))
        audit = InMemoryAudit()
        use_case = _use_case(documents, templates, reanalysis, audit)

        result = await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert result.job_id == JOB_ID
        assert result.document_id == DOCUMENT_ID
        assert result.template_id == TEMPLATE_ID
        assert result.template_version == 2
        assert reanalysis.jobs == [(DOCUMENT_ID, TEMPLATE_ID, 2)]

    async def test_reanalysis_is_audited(self) -> None:
        """The audit log records that a document was reanalyzed."""
        documents = InMemoryDocument(_document())
        templates = InMemoryTemplates([_template(version=2)])
        reanalysis = InMemoryReanalysis(_state(), current=_analysis(template_version=1))
        audit = InMemoryAudit()
        use_case = _use_case(documents, templates, reanalysis, audit)

        await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert [event.action for event in audit.events] == ["document.reanalyzed"]
        assert audit.events[0].entity_id == DOCUMENT_ID


class TestReanalysisStatus:
    """CA-04: the status determines whether the UI offers the action."""

    async def test_status_is_not_queried_without_permission(self) -> None:
        """Without `documents.analyze`, the status is not returned (ADR-30)."""
        templates = InMemoryTemplates()
        reanalysis = InMemoryReanalysis(_state(), current=_analysis(template_version=1))
        use_case = QueryReanalysisStatus(templates=templates, reanalysis=reanalysis)

        with pytest.raises(ForbiddenError) as exception:
            await use_case.execute(DOCUMENT_ID, _context("documents.view"))

        assert exception.value.http_status == 403
        assert reanalysis.documents_read == 0
        assert reanalysis.analyses_read == 0
        assert templates.reads == 0

    async def test_status_reports_reanalysis_is_available(self) -> None:
        """Reanalysis can be requested when the template has changed."""
        reanalysis = InMemoryReanalysis(_state(), current=_analysis(template_version=1))
        use_case = QueryReanalysisStatus(
            templates=InMemoryTemplates([_template(version=2)]),
            reanalysis=reanalysis,
        )

        result = await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert result.can_reanalyze is True
        assert result.reason is None
        assert result.active_template_id == TEMPLATE_ID
        assert result.active_template_version == 2
        assert result.analysis_template_id == TEMPLATE_ID
        assert result.analysis_template_version == 1

    async def test_status_explains_why_reanalysis_is_unavailable(self) -> None:
        """Each reason explains what is missing without raising the creation flow's 409."""
        reanalysis = InMemoryReanalysis(
            _state(status="in_progress"),
            current=_analysis(template_version=1),
        )
        use_case = QueryReanalysisStatus(
            templates=InMemoryTemplates([_template(version=2)]),
            reanalysis=reanalysis,
        )

        result = await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert result.can_reanalyze is False
        assert result.reason == "document_in_progress"

    async def test_another_users_document_status_is_404(self) -> None:
        """Another user's document is not queried."""
        use_case = QueryReanalysisStatus(
            templates=InMemoryTemplates(),
            reanalysis=InMemoryReanalysis(None),
        )

        with pytest.raises(NotFoundError) as exception:
            await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert exception.value.http_status == 404

    async def test_status_without_analysis_reports_no_analysis(self) -> None:
        """Without a previous analysis, reanalysis is unavailable, and the status says so."""
        reanalysis = InMemoryReanalysis(_state(), current=None)
        use_case = QueryReanalysisStatus(
            templates=InMemoryTemplates([_template(version=2)]),
            reanalysis=reanalysis,
        )

        result = await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert result.can_reanalyze is False
        assert result.reason == "document_without_analysis"

    async def test_status_with_same_template_reports_no_change(self) -> None:
        """With the same template and version, there is nothing to update."""
        reanalysis = InMemoryReanalysis(_state(), current=_analysis(template_version=2))
        use_case = QueryReanalysisStatus(
            templates=InMemoryTemplates([_template(version=2)]),
            reanalysis=reanalysis,
        )

        result = await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert result.can_reanalyze is False
        assert result.reason == "template_unchanged"


class TestDocumentComparison:
    """CA-12: compare the document's analyses by risk."""

    async def test_comparison_is_not_performed_without_permission(self) -> None:
        """Without `documents.analyze`, the comparison is not returned (ADR-30)."""
        reanalysis = InMemoryReanalysis(_state(), current=_analysis())
        use_case = CompareDocumentAnalyses(reanalysis=reanalysis)

        with pytest.raises(ForbiddenError) as exception:
            await use_case.execute(DOCUMENT_ID, _context("documents.view"))

        assert exception.value.http_status == 403
        assert reanalysis.documents_read == 0
        assert reanalysis.analyses_read == 0

    async def test_comparison_returns_three_groups(self) -> None:
        """Risks are classified as persisting, new, or removed, with field counts."""
        previous = CurrentAnalysis(
            id=ANALYSIS_ID,
            document_id=DOCUMENT_ID,
            template_id=TEMPLATE_ID,
            template_version=1,
            risks=[
                {
                    "key": "r-a",
                    "title": "Credentials",
                    "data": {"severity": "High"},
                },
                {
                    "key": "r-d",
                    "title": "Personal data",
                    "data": {"severity": "Medium"},
                },
            ],
        )
        current = CurrentAnalysis(
            id=ANALYSIS_ID,
            document_id=DOCUMENT_ID,
            template_id=TEMPLATE_ID,
            template_version=2,
            risks=[
                {
                    "key": "r-a",
                    "title": "Credentials",
                    "data": {"severity": "Low"},
                },
                {
                    "key": "r-c",
                    "title": "Open services",
                    "data": {"severity": "Low"},
                },
            ],
        )
        use_case = CompareDocumentAnalyses(
            reanalysis=InMemoryReanalysis(_state(), current=current, previous=previous)
        )

        result = await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert result is not None
        assert [risk.key for risk in result.persisting] == ["r-a"]
        assert result.persisting[0].data_changed is True
        assert [risk.key for risk in result.new] == ["r-c"]
        assert [risk.key for risk in result.disappeared] == ["r-d"]
        assert result.different_templates is True

    async def test_no_previous_analysis_means_no_comparison(self) -> None:
        """A document without history has nothing to compare against."""
        use_case = CompareDocumentAnalyses(
            reanalysis=InMemoryReanalysis(_state(), current=_analysis(), previous=None)
        )

        result = await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert result is None

    async def test_another_users_document_is_not_compared(self) -> None:
        """Another user's document returns 404, not an empty comparison."""
        use_case = CompareDocumentAnalyses(reanalysis=InMemoryReanalysis(None))

        with pytest.raises(NotFoundError) as exception:
            await use_case.execute(DOCUMENT_ID, _context("documents.analyze"))

        assert exception.value.http_status == 404
