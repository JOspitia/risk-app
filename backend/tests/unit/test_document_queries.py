"""Output contracts for document queries (HU-09)."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

import pytest

from app.adapters.http.schemas.documents import AnalysisResource, AnalysisRiskResource
from app.adapters.supabase.documents import AnalysisRepositorySupabase, _map_document
from app.application.use_cases.documents import BlockSummaryDTO, DocumentAnalysisDTO

pytestmark = pytest.mark.unit

DOCUMENT_ID = UUID("d81a0000-0000-4000-8000-000000000002")
TEMPLATE_ID = UUID("e91a0000-0000-4000-8000-000000000003")


def test_risk_dto_discards_internal_fields() -> None:
    risk = AnalysisRiskResource.model_validate(
        {
            "key": "r-1",
            "title": "Finding",
            "description": "Verifiable description.",
            "data": {"category": "operational"},
            "evidence": {"pages": [1], "quote": "Literal quote"},
            "confidence": "high",
            "user_id": "internal",
            "sha256_hash": "internal",
            "file_path": "internal",
        },
    )

    response = risk.model_dump(by_alias=True)
    assert response["key"] == "r-1"
    assert "user_id" not in response
    assert "sha256" not in response
    assert "file_path" not in response


def test_missing_confidence_does_not_invalidate_manually_transcribed_findings() -> None:
    risk = AnalysisRiskResource.model_validate(
        {
            "key": "C.1",
            "title": "Broken authorization",
            "description": "A synthetic finding.",
            "data": {"code": "C.1"},
            "evidence": {"pages": [4], "quote": "Source quote"},
            "confidence": None,
        },
    )
    assert risk.confidence is None


def test_document_without_organization_maps_to_personal_scope() -> None:
    document = _map_document(
        {
            "id": "c7f420c7-1d7f-4e47-9548-773cff78e400",
            "user_id": "be1ea5bd-2ad9-4766-a2b9-7952ac31f923",
            "organization_id": None,
            "file_name": "personal.pdf",
            "sha256_hash": "a" * 64,
            "total_pages": 1,
            "size_bytes": 1024,
        },
    )

    assert document.organization_id is None


def _analysis_row(**overrides: Any) -> dict[str, Any]:
    """An analysis row as PostgREST returns it."""
    row: dict[str, Any] = {
        "document_id": str(DOCUMENT_ID),
        "total_chunks": 2,
        "executive_summary": "The document exposes credentials in plain text.",
        "risks": [],
        "summaries": [{"index": 0, "pages": "1-3", "summary": "Chunk summary."}],
        "template_version": 2,
        "template_id": str(TEMPLATE_ID),
        "created_at": "2026-12-03T14:30:00+00:00",
    }
    row.update(overrides)
    return row


class FakeAnalysisClient:
    """Data client double that records every query it receives."""

    def __init__(self, analysis: dict[str, Any] | None, template: dict[str, Any] | None):
        self.analysis = analysis
        self.template = template
        self.queries: list[tuple[str, str, dict[str, str]]] = []

    async def select(
        self,
        table: str,
        columns: str,
        filters: dict[str, str],
        *,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        self.queries.append((table, columns, filters))
        if table == "document_analyses":
            return [self.analysis] if self.analysis else []
        if table == "extraction_templates":
            return [self.template] if self.template else []
        raise AssertionError(f"Unexpected table: {table}")


async def test_analysis_names_the_template_and_reports_when_it_was_analyzed() -> None:
    """The response says which template produced the analysis and when."""
    client = FakeAnalysisClient(_analysis_row(), {"id": str(TEMPLATE_ID), "name": "Generic v1"})

    saved = await AnalysisRepositorySupabase(client).get(DOCUMENT_ID)  # type: ignore[arg-type]

    assert saved is not None
    assert saved.template_name == "Generic v1"
    assert saved.analyzed_at == datetime.fromisoformat("2026-12-03T14:30:00+00:00")
    assert saved.template_version == 2
    # One batched read for the template: never one query per analysis.
    assert [table for table, _, _ in client.queries] == [
        "document_analyses",
        "extraction_templates",
    ]
    assert client.queries[1][2] == {"id": f"eq.{TEMPLATE_ID}"}


async def test_template_name_is_null_when_the_template_is_not_visible() -> None:
    """RLS hides the template: the name stays null and the analysis is still returned."""
    client = FakeAnalysisClient(_analysis_row(), None)

    saved = await AnalysisRepositorySupabase(client).get(DOCUMENT_ID)  # type: ignore[arg-type]

    assert saved is not None
    assert saved.template_name is None
    assert saved.analyzed_at is not None
    assert saved.total_blocks == 2


async def test_template_name_is_null_when_the_analysis_has_no_template() -> None:
    """An analysis without `template_id` does not query templates at all."""
    client = FakeAnalysisClient(_analysis_row(template_id=None), None)

    saved = await AnalysisRepositorySupabase(client).get(DOCUMENT_ID)  # type: ignore[arg-type]

    assert saved is not None
    assert saved.template_name is None
    assert [table for table, _, _ in client.queries] == ["document_analyses"]


async def test_unknown_analysis_timestamp_is_null() -> None:
    """A missing `created_at` is reported as unknown, not as a fabricated date."""
    client = FakeAnalysisClient(_analysis_row(created_at=None), None)

    saved = await AnalysisRepositorySupabase(client).get(DOCUMENT_ID)  # type: ignore[arg-type]

    assert saved is not None
    assert saved.analyzed_at is None


def test_analysis_resource_exposes_the_new_fields_and_no_internal_column() -> None:
    """`template_name` and `analyzed_at` are public; `template_id` and `model` are not."""
    resource = AnalysisResource.from_dto(
        DocumentAnalysisDTO(
            document_id=DOCUMENT_ID,
            total_chunks=2,
            executive_summary="Summary.",
            risks=[],
            summaries=[BlockSummaryDTO(index=0, pages="1-3", summary="Chunk summary.")],
            template_version=2,
            template_name="Generic v1",
            analyzed_at=datetime.fromisoformat("2026-12-03T14:30:00+00:00"),
        ),
    )

    response = resource.model_dump(by_alias=True, mode="json")
    assert response["template_name"] == "Generic v1"
    assert response["analyzed_at"].startswith("2026-12-03T14:30:00")
    assert "template_id" not in response
    assert "user_id" not in response
    assert "model" not in response


def test_analysis_resource_accepts_a_null_template_name() -> None:
    """A null template name and a null timestamp are part of the contract."""
    resource = AnalysisResource.from_dto(
        DocumentAnalysisDTO(
            document_id=DOCUMENT_ID,
            total_chunks=1,
            executive_summary=None,
            risks=[],
            summaries=[],
            template_version=None,
            template_name=None,
            analyzed_at=None,
        ),
    )

    response = resource.model_dump(by_alias=True, mode="json")
    assert response["template_name"] is None
    assert response["analyzed_at"] is None
    assert response["template_version"] is None
