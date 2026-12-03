"""English HTTP contract tests for extraction-template resources."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.adapters.http.schemas.templates import (
    CreateTemplateRequest,
    EditTemplateRequest,
    TemplateDetailResource,
    TemplateFilterOptionResource,
    TemplateVersionResource,
)
from app.application.dto.templates import TemplateFilterOptionDTO

pytestmark = pytest.mark.unit

SCHEMA = {"type": "object", "properties": {}}


def test_create_request_accepts_english_fields_and_ignores_authoritative_metadata() -> None:
    request = CreateTemplateRequest.model_validate(
        {
            "name": "Template",
            "instruction": "Extract facts",
            "schema": SCHEMA,
            "version": 99,
            "active": False,
            "organization_id": str(UUID(int=5)),
        }
    )

    assert request.to_command().name == "Template"
    assert request.to_command().instruction == "Extract facts"
    assert request.to_command().schema == SCHEMA


def test_edit_request_accepts_but_ignores_english_name() -> None:
    request = EditTemplateRequest.model_validate(
        {"name": "Ignored rename", "instruction": "Updated", "schema": SCHEMA}
    )

    assert request.to_command().name == "Ignored rename"
    assert request.model_dump(by_alias=True) == {
        "name": "Ignored rename",
        "instruction": "Updated",
        "schema": SCHEMA,
    }


def test_template_responses_serialize_all_template_keys_in_english() -> None:
    template_id = UUID(int=1)
    detail = TemplateDetailResource(
        template_id=template_id,
        name="Template",
        version=2,
        active=True,
        organization_id=UUID(int=2),
        is_system=False,
        versions=[
            TemplateVersionResource(
                version=2,
                active=True,
                instruction="Extract",
                schema=SCHEMA,
                analysis=3,
                created_at=datetime(2026, 12, 1, tzinfo=UTC),
            )
        ],
    )
    option = TemplateFilterOptionResource.from_dto(
        TemplateFilterOptionDTO(template_id, "Template", 2, True, False, 3)
    )

    assert set(detail.model_dump(by_alias=True)) == {
        "template_id",
        "name",
        "version",
        "active",
        "organization_id",
        "is_system",
        "versions",
    }
    assert set(detail.model_dump(by_alias=True)["versions"][0]) == {
        "version",
        "active",
        "instruction",
        "schema",
        "analyses",
        "created_at",
    }
    assert set(option.model_dump(by_alias=True)) == {
        "template_id",
        "name",
        "version",
        "active",
        "is_system",
        "analyses",
    }


def test_write_request_rejects_unknown_keys_and_requires_english_contract_fields() -> None:
    with pytest.raises(ValidationError):
        CreateTemplateRequest.model_validate(
            {"name": "Template", "instruction": "Extract", "schema": SCHEMA, "actve": True}
        )
