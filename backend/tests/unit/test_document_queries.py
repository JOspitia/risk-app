"""Output contracts for document queries (HU-09)."""

from __future__ import annotations

import pytest

from app.adapters.http.schemas.documents import RiesgoResource
from app.adapters.supabase.documents import _map_document

pytestmark = pytest.mark.unit


def test_risk_dto_discards_internal_fields() -> None:
    risk = RiesgoResource.model_validate(
        {
            "clave": "r-1",
            "titulo": "Finding",
            "descripcion": "Verifiable description.",
            "datos": {"categoria": "operativo"},
            "evidencia": {"paginas": [1], "cita": "Literal quote"},
            "confianza": "alta",
            "usuario_id": "interno",
            "hash_sha256": "interno",
            "ruta_archivo": "interno",
        },
    )

    response = risk.model_dump(by_alias=True)
    assert response["key"] == "r-1"
    assert "user_id" not in response
    assert "sha256" not in response
    assert "file_path" not in response


def test_missing_confidence_does_not_invalidate_manually_transcribed_findings() -> None:
    risk = RiesgoResource.model_validate(
        {
            "clave": "C.1",
            "titulo": "Broken authorization",
            "descripcion": "A synthetic finding.",
            "datos": {"codigo": "C.1"},
            "evidencia": {"paginas": [4], "cita": "Source quote"},
            "confianza": None,
        },
    )
    assert risk.confianza is None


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
