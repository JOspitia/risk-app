"""The sample seeder describes the `data` object of a risk inside the envelope."""

from __future__ import annotations

from uuid import UUID

from scripts.seed_sample_templates import (
    INSTRUCTION,
    NO_ACTIVE_VERSION_WARNING,
    SAMPLE_TEMPLATE_NAMESPACE,
    TEMPLATES,
    build_instruction,
    build_schema,
    sample_template_id,
)

from app.domain.services.template_schema_validation import (
    validate_template_instruction,
    validate_template_schema,
)

# Fields the envelope of the pipeline already carries: they must not be
# declared again as data fields, or the model can emit an empty `data`.
ENVELOPE_FIELDS = {"title", "description"}
DATA_FIELDS = {"code", "score", "severity", "recommendation"}


def test_five_examples_have_unique_names_and_valid_schemas() -> None:
    assert len(TEMPLATES) == 5
    assert len({template.name for template in TEMPLATES}) == 5

    for template in TEMPLATES:
        validate_template_schema(build_schema(template))
        validate_template_instruction(build_instruction(template))


def test_fields_are_data_fields_of_the_envelope() -> None:
    fields = {field for template in TEMPLATES for field in template.fields}

    assert fields == DATA_FIELDS
    assert not fields & ENVELOPE_FIELDS


def test_schema_keeps_types_descriptions_and_no_required_field() -> None:
    for template in TEMPLATES:
        schema = build_schema(template)
        assert schema["required"] == []
        assert schema["additionalProperties"] is False

        properties = schema["properties"]
        assert isinstance(properties, dict)
        assert set(properties) == set(template.fields)
        for field, definition in properties.items():
            expected_type = ["number", "null"] if field == "score" else ["string", "null"]
            assert definition["type"] == expected_type
            assert definition["description"]


def test_instruction_fills_the_data_fields_inside_the_envelope() -> None:
    assert "one object for each" not in INSTRUCTION.lower()
    assert "data fields" in INSTRUCTION
    assert "do not infer" in INSTRUCTION
    assert "do not invent" in INSTRUCTION
    assert "null" in INSTRUCTION


def test_instruction_of_a_template_appends_its_description() -> None:
    for template in TEMPLATES:
        assert build_instruction(template) == f"{INSTRUCTION} {template.description}"


def test_seeded_id_is_derived_from_the_organization_and_the_name() -> None:
    organization_id = "6f1b7a4e-0f0a-4a2f-9a4e-2b7a1c9d3e5f"

    assert sample_template_id(organization_id, TEMPLATES[0].name) == sample_template_id(
        organization_id, TEMPLATES[0].name
    )
    assert sample_template_id(organization_id, TEMPLATES[0].name) != sample_template_id(
        organization_id, TEMPLATES[1].name
    )
    assert UUID("9a4860fa-9c0a-4a3c-a5d3-843be49c2fe1") == SAMPLE_TEMPLATE_NAMESPACE


def test_warning_names_the_analysis_error() -> None:
    assert "No active template versions are available for analysis." in NO_ACTIVE_VERSION_WARNING
