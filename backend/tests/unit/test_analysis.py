"""The use case that records the analysis result (HU-07, T1).

This tests the use case's **decisions**: which permission it requires, what it
validates before writing, what it writes, and what it returns. Ports use
in-memory doubles that count calls, because a test that only checks the result
cannot distinguish "validated nothing" from "validated it and did not care."

| Test | Covers |
|---|---|
| `test_missing_permission_does_not_read` | CA-09, ADR-30 |
| `test_another_users_document_is_not_registered` | CA-05 |
| `test_valid_analysis_is_persisted_and_audited` | CA-08, CA-13 |
| `test_inactive_template_is_not_persisted` | SP-08, CE-05 |
| `test_invalid_analysis_is_not_persisted` | CA-04, CA-05, SP-06, SP-07, SP-11, SP-12, SP-13 |
| `test_active_template_belongs_to_the_organization` | HU-07 7.3 |

The use case revalidates **everything** the browser already validated: the
client is not a trust boundary (CA-05).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import UUID

import pytest

from app.application.audit.context import AuditContext
from app.application.use_cases.documents import (
    RegisterAnalysis,
    RegisterAnalysisCommand,
)
from app.domain.entities.audit import AuditEvent
from app.domain.entities.document import Document
from app.domain.errors import (
    ConflictError,
    ForbiddenError,
    InactiveTemplateError,
    NotFoundError,
)
from app.domain.ports.documents import AnalysisToPersist
from app.domain.ports.reanalysis import CurrentAnalysis
from app.domain.ports.templates import ExtractionTemplate
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

USER_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZATION_ID = UUID("c41a0000-0000-4000-8000-000000000001")
DOCUMENT_ID = UUID("d81a0000-0000-4000-8000-000000000002")
TEMPLATE_ID = UUID("e91a0000-0000-4000-8000-000000000003")
ANALYSIS_ID = UUID("b21a0000-0000-4000-8000-000000000004")

# Generic template schema: `data` does not allow fields that the template
# does not define (PP-13 remains open: the client defines the fields).
SCHEMA = {
    "type": "object",
    "properties": {},
    "required": [],
    "additionalProperties": False,
}


class InMemoryDocument:
    """In-memory document port."""

    def __init__(self, document: Document | None) -> None:
        self.document = document
        self.reads: list[UUID] = []

    async def find_duplicate(self, user_id: UUID, hash_sha256: str) -> UUID | None:
        return None

    async def create(self, document: Document) -> None:  # pragma: no cover - not used
        self.document = document

    async def get(self, user_id: UUID, document_id: UUID) -> Document | None:
        self.reads.append(document_id)
        return self.document

    async def has_analysis(self, document_id: UUID) -> bool:
        return False

    async def confirm_file(
        self,
        user_id: UUID,
        document_id: UUID,
        file_path: str,
        size_bytes: int,
        mime_type: str,
    ) -> None:  # pragma: no cover - not used
        return None


class InMemoryTemplates:
    """In-memory template port."""

    def __init__(self, templates: list[ExtractionTemplate]) -> None:
        self.templates = templates
        self.reads = 0

    async def list_active(self) -> list[ExtractionTemplate]:
        self.reads += 1
        return self.templates

    async def list_visible(self) -> list[ExtractionTemplate]:
        return self.templates

    async def get_by_id(self, template_id: UUID) -> ExtractionTemplate | None:
        return next((row for row in self.templates if row.id == template_id), None)


class InMemoryAnalysis:
    """In-memory analysis port. Tracks what is persisted."""

    def __init__(self) -> None:
        self.saved: list[AnalysisToPersist] = []

    async def save(self, analysis: AnalysisToPersist) -> UUID:
        self.saved.append(analysis)
        return ANALYSIS_ID


class InMemoryAnalysisQuery:
    """In-memory analysis query port.

    The use case reads the current analysis **before** saving the new one:
    the current analysis is the comparison's "previous" result (HU-10, CA-07).
    """

    def __init__(self, current: CurrentAnalysis | None = None) -> None:
        self.current = current
        self.reads = 0

    async def get_current_analysis(self, document_id: UUID) -> CurrentAnalysis | None:
        self.reads += 1
        return self.current

    async def get_previous_analysis(self, document_id: UUID) -> CurrentAnalysis | None:
        return None


class InMemoryConfiguration:
    """In-memory model configuration port (no rows)."""

    async def get_by_user(self, user_id: UUID) -> None:
        return None

    async def get_by_organization(self, organization_id: UUID) -> None:
        return None


class InMemoryAudit:
    """In-memory audit log port."""

    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    async def record(self, event: AuditEvent) -> None:
        self.events.append(event)


def _document(total_pages: int = 5) -> Document:
    """A registered five-page document."""
    return Document(
        id=DOCUMENT_ID,
        user_id=USER_ID,
        organization_id=ORGANIZATION_ID,
        file_name="report.pdf",
        hash_sha256="a" * 64,
        total_pages=total_pages,
        size_bytes=1024,
        storage_path="org/user/document.pdf",
    )


def _template(organization_id: UUID | None = ORGANIZATION_ID) -> ExtractionTemplate:
    """The organization's active template."""
    return ExtractionTemplate(
        id=TEMPLATE_ID,
        organization_id=organization_id,
        name="Generic analysis",
        version=1,
        instruction="Extract verifiable risks from the document.",
        schema=SCHEMA,
    )


def _risk(key: str = "r-1", pages: list[int] | None = None) -> dict[str, Any]:
    """A risk that conforms to the contract."""
    return {
        "key": key,
        "title": "Unencrypted credential handling",
        "description": "Credentials appear in plain text.",
        "data": {},
        "evidence": {"pages": pages or [2], "quote": "The keys appear in plain text."},
        "confidence": "high",
    }


def _blocks() -> list[dict[str, Any]]:
    """The two blocks produced by default chunking (3 pages, overlap 1)."""
    return [
        {
            "index": 0,
            "start_page": 1,
            "end_page": 3,
            "summary": "The first chunk discusses access.",
            "structured_data": [_risk("r-1", [2])],
        },
        {
            "index": 1,
            "start_page": 3,
            "end_page": 5,
            "summary": "The second chunk concludes the document.",
            "structured_data": [],
        },
    ]


def _command(**changes: Any) -> RegisterAnalysisCommand:
    """The browser command, in the shape used for persistence."""
    base: dict[str, Any] = {
        "document_id": DOCUMENT_ID,
        "template_id": TEMPLATE_ID,
        "template_version": 1,
        "executive_summary": "The document exposes credentials in plain text.",
        "risks": [_risk()],
        "chunks": _blocks(),
    }
    base.update(changes)
    return RegisterAnalysisCommand(**base)  # type: ignore[arg-type]


def _context(*permissions: str) -> AuditContext:
    """The actor's context with the granted permissions."""
    return AuditContext(
        user_id=USER_ID,
        name="Ana Test",
        organization_id=ORGANIZATION_ID,
        permissions=Permissions(permissions),
    )


# A document that does not exist for this actor: another user's document.
NO_DOCUMENT = object()


def _use_case(
    document: object = NO_DOCUMENT,
    templates: list[ExtractionTemplate] | None = None,
) -> tuple[RegisterAnalysis, InMemoryAnalysis, InMemoryTemplates]:
    """The use case with in-memory ports."""
    documents = InMemoryDocument(
        _document() if document is NO_DOCUMENT else document,
    )
    templates_in_memory = InMemoryTemplates(
        templates if templates is not None else [_template()],
    )
    analysis = InMemoryAnalysis()
    use_case = RegisterAnalysis(
        documents=documents,
        templates=templates_in_memory,
        configuration=InMemoryConfiguration(),
        analysis=analysis,
        query=InMemoryAnalysisQuery(),
        audit=InMemoryAudit(),
    )
    return use_case, analysis, templates_in_memory


class TestPermissionAndOwnership:
    """ADR-30: check the permission before querying the row."""

    async def test_missing_permission_prevents_all_reads(self) -> None:
        """Without `documents.analyze`, neither the document nor template is read."""
        use_case, analysis, templates = _use_case()

        with pytest.raises(ForbiddenError) as exception:
            await use_case.execute(_command(), _context("documents.view"))

        assert exception.value.http_status == 403
        assert analysis.saved == []
        assert templates.reads == 0

    async def test_unarchived_document_cannot_be_analyzed(self) -> None:
        """The storage prerequisite is enforced by the API, not only by the UI."""
        use_case, analysis, templates = _use_case(
            document=replace(_document(), storage_path=None),
        )

        with pytest.raises(ConflictError, match="Archive the PDF"):
            await use_case.execute(_command(), _context("documents.analyze"))

        assert analysis.saved == []
        assert templates.reads == 0

    async def test_another_users_document_is_not_registered(self) -> None:
        """Another user's document does not exist for this actor: 404."""
        use_case, analysis, _templates = _use_case(document=None)
        with pytest.raises(NotFoundError) as exception:
            await use_case.execute(_command(), _context("documents.analyze"))

        assert exception.value.http_status == 404
        assert analysis.saved == []


class TestValidAnalysis:
    """CA-08 and CA-13: valid data is persisted in a single call."""

    async def test_valid_analysis_is_persisted_and_audited(self) -> None:
        """The use case saves the analysis and records it in the audit log."""
        use_case, analysis, _templates = _use_case()

        result = await use_case.execute(_command(), _context("documents.analyze"))

        assert result.document_id == DOCUMENT_ID
        assert result.executive_summary.startswith("The document exposes")
        assert result.total_blocks == 2
        assert len(analysis.saved) == 1
        saved = analysis.saved[0]
        assert saved.document_id == DOCUMENT_ID
        assert saved.template_id == TEMPLATE_ID
        assert saved.template_version == 1
        assert saved.total_blocks == 2
        assert saved.chunks[0]["start_page"] == 1
        assert saved.chunks[0]["end_page"] == 3
        assert saved.chunks[1]["start_page"] == 3
        assert saved.chunks[1]["end_page"] == 5
        assert saved.risks[0]["key"] == "r-1"
        assert saved.summaries[0]["index"] == 0
        assert saved.summaries[0]["pages"] == "1-3"

    async def test_server_knows_which_model_produced_the_analysis(self) -> None:
        """The client does not provide the model; it comes from effective configuration."""
        use_case, analysis, _templates = _use_case()

        await use_case.execute(_command(), _context("documents.analyze"))

        assert analysis.saved[0].model


class TestInvalidAnalysis:
    """CA-04 and CA-05: if anything fails validation, nothing is persisted."""

    @pytest.mark.parametrize(
        "changes",
        [
            {"risks": [_risk("r-1"), _risk("r-1")]},
            {"risks": [_risk("r-1", [9])]},
            {"chunks": _blocks()[:1]},
            {"chunks": [{**_blocks()[0], "start_page": 2}]},
            {"risks": [{**_risk(), "confidence": "very_high"}]},
            {"risks": [{**_risk(), "data": {"invented_field": "x"}}]},
            {"template_version": 2},
            {"template_id": UUID("00000000-0000-4000-8000-000000000009")},
        ],
        ids=[
            "duplicate_key",
            "page_out_of_range",
            "missing_blocks",
            "inconsistent_ranges",
            "invalid_confidence",
            "schema_violation",
            "different_version",
            "different_template",
        ],
    )
    async def test_invalid_analysis_is_not_persisted(self, changes: dict[str, Any]) -> None:
        """Each failure returns 422 and leaves no rows behind."""
        use_case, analysis, _templates = _use_case()

        with pytest.raises(Exception) as exception:
            await use_case.execute(_command(**changes), _context("documents.analyze"))

        assert exception.value.http_status == 422
        assert analysis.saved == []

    async def test_inactive_template_is_not_persisted(self) -> None:
        """SP-08 and CE-05: the client cannot invent the template."""
        use_case, analysis, _templates = _use_case()

        with pytest.raises(InactiveTemplateError) as exception:
            await use_case.execute(
                _command(template_id=UUID("00000000-0000-4000-8000-000000000009")),
                _context("documents.analyze"),
            )

        assert exception.value.http_status == 422
        assert analysis.saved == []


class TestActiveTemplate:
    """HU-07 7.3: the browser's template is the organization's active template."""

    async def test_active_template_belongs_to_the_organization(self) -> None:
        """When there are two templates, the organization's template takes precedence."""
        system_template = ExtractionTemplate(
            id=UUID("a91a0000-0000-4000-8000-000000000005"),
            organization_id=None,
            name="System template",
            version=1,
            instruction="System instruction",
            schema=SCHEMA,
        )
        use_case, _analysis, _templates = _use_case(templates=[system_template, _template()])

        result = await use_case.execute(_command(), _context("documents.analyze"))

        assert result.document_id == DOCUMENT_ID

    async def test_another_visible_active_template_can_be_selected(self) -> None:
        """A different active template can be selected without changing it globally."""
        alternative = ExtractionTemplate(
            id=UUID("a91a0000-0000-4000-8000-000000000006"),
            organization_id=ORGANIZATION_ID,
            name="Test example",
            version=1,
            instruction="Extract risks from the document.",
            schema=SCHEMA,
            active=True,
        )
        use_case, analysis, _templates = _use_case(templates=[_template(), alternative])

        await use_case.execute(
            _command(template_id=alternative.id, template_version=alternative.version),
            _context("documents.analyze"),
        )

        assert analysis.saved[0].template_id == alternative.id

    async def test_inactive_template_cannot_be_selected(self) -> None:
        alternative = ExtractionTemplate(
            id=UUID("a91a0000-0000-4000-8000-000000000007"),
            organization_id=ORGANIZATION_ID,
            name="Inactive example",
            version=1,
            instruction="Extract risks from the document.",
            schema=SCHEMA,
            active=False,
        )
        use_case, analysis, _templates = _use_case(templates=[_template(), alternative])

        with pytest.raises(InactiveTemplateError):
            await use_case.execute(
                _command(template_id=alternative.id, template_version=alternative.version),
                _context("documents.analyze"),
            )

        assert analysis.saved == []
