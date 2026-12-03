"""English HTTP contract tests for extraction-template resources."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.adapters.http.schemas.templates import (
    CrearPlantillaRequest,
    EditarPlantillaRequest,
    OpcionFiltroPlantillaResource,
    PlantillaDetalleResource,
    PlantillaVersionResource,
)
from app.application.dto.templates import OpcionFiltroPlantillaDTO

pytestmark = pytest.mark.unit

ESQUEMA = {"type": "object", "properties": {}}


def test_create_request_accepts_english_fields_and_ignores_authoritative_metadata() -> None:
    request = CrearPlantillaRequest.model_validate(
        {
            "name": "Template",
            "instruction": "Extract facts",
            "schema": ESQUEMA,
            "version": 99,
            "active": False,
            "organization_id": str(UUID(int=5)),
        }
    )

    assert request.to_command().name == "Template"
    assert request.to_command().instruccion == "Extract facts"
    assert request.to_command().esquema == ESQUEMA


def test_edit_request_accepts_but_ignores_english_name() -> None:
    request = EditarPlantillaRequest.model_validate(
        {"name": "Ignored rename", "instruction": "Updated", "schema": ESQUEMA}
    )

    assert request.to_command().name == "Ignored rename"
    assert request.model_dump(by_alias=True) == {
        "name": "Ignored rename",
        "instruction": "Updated",
        "schema": ESQUEMA,
    }


def test_template_responses_serialize_all_template_keys_in_english() -> None:
    template_id = UUID(int=1)
    detail = PlantillaDetalleResource(
        plantilla_id=template_id,
        name="Template",
        version=2,
        active=True,
        organization_id=UUID(int=2),
        es_del_sistema=False,
        versiones=[
            PlantillaVersionResource(
                version=2,
                active=True,
                instruccion="Extract",
                esquema=ESQUEMA,
                analysis=3,
                creado_en=datetime(2026, 12, 1, tzinfo=UTC),
            )
        ],
    )
    option = OpcionFiltroPlantillaResource.desde_dto(
        OpcionFiltroPlantillaDTO(template_id, "Template", 2, True, False, 3)
    )

    assert set(detail.model_dump(by_alias=True)) == {
        "template_id", "name", "version", "active", "organization_id", "is_system", "versions"
    }
    assert set(detail.model_dump(by_alias=True)["versions"][0]) == {
        "version", "active", "instruction", "schema", "analyses", "created_at"
    }
    assert set(option.model_dump(by_alias=True)) == {
        "template_id", "name", "version", "active", "is_system", "analyses"
    }


def test_write_request_rejects_unknown_keys_and_requires_english_contract_fields() -> None:
    with pytest.raises(ValidationError):
        CrearPlantillaRequest.model_validate(
            {"name": "Template", "instruction": "Extract", "schema": ESQUEMA, "actve": True}
        )
