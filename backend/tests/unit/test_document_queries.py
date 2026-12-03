"""Output contracts for document queries (HU-09)."""

from __future__ import annotations

import pytest

from app.adapters.http.schemas.documents import AnalysisRiskResource
from app.adapters.supabase.documents import _map_document

pytestmark = pytest.mark.unit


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
