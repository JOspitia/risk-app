"""The analysis request accepts the public English OpenAPI shape."""

from uuid import UUID

import pytest

from app.adapters.http.schemas.documents import RegisterAnalysisRequest

pytestmark = pytest.mark.unit


def test_analysis_request_maps_english_fields_to_the_use_case_command() -> None:
    template_id = UUID("e91a0000-0000-4000-8000-000000000003")
    request = RegisterAnalysisRequest.model_validate(
        {
            "template_id": str(template_id),
            "template_version": 2,
            "executive_summary": "Executive summary",
            "risks": [
                {
                    "key": "r-1",
                    "title": "Finding",
                    "description": "A verifiable finding",
                    "data": {"category": "security"},
                    "evidence": {"pages": [2], "quote": "Source text"},
                    "confidence": "high",
                }
            ],
            "chunks": [
                {
                    "index": 0,
                    "start_page": 1,
                    "end_page": 3,
                    "summary": "Chunk summary",
                    "risks": [],
                }
            ],
        }
    )

    command = request.to_command(UUID("d81a0000-0000-4000-8000-000000000002"))

    assert command.template_id == template_id
    assert command.template_version == 2
    assert command.executive_summary == "Executive summary"
    assert command.chunks == [
        {
            "index": 0,
            "start_page": 1,
            "end_page": 3,
            "summary": "Chunk summary",
            "structured_data": [],
        }
    ]
    assert command.risks[0]["evidence"] == {"pages": [2], "quote": "Source text"}
    assert command.risks[0]["confidence"] == "high"
