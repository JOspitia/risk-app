"""The analysis request accepts the public English OpenAPI shape."""

from uuid import UUID

import pytest

from app.adapters.http.schemas.documents import RegistrarAnalisisRequest

pytestmark = pytest.mark.unit


def test_analysis_request_maps_english_fields_to_the_use_case_command() -> None:
    template_id = UUID("e91a0000-0000-4000-8000-000000000003")
    request = RegistrarAnalisisRequest.model_validate(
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
                    "confidence": "alta",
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

    assert command.plantilla_id == template_id
    assert command.plantilla_version == 2
    assert command.resumen_ejecutivo == "Executive summary"
    assert command.chunks == [
        {
            "indice": 0,
            "pagina_inicio": 1,
            "pagina_fin": 3,
            "resumen": "Chunk summary",
            "datos_estructurados": [],
        }
    ]
    assert command.risks[0]["evidencia"] == {"paginas": [2], "cita": "Source text"}
    assert command.risks[0]["confianza"] == "alta"
