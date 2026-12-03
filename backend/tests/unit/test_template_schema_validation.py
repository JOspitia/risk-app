"""A template schema cannot repeat a field the envelope already carries."""

from __future__ import annotations

import pytest

from app.domain.errors import InvalidTemplateSchemaError
from app.domain.services.template_schema_validation import (
    RESERVED_TEMPLATE_FIELD_NAMES,
    validate_template_schema,
)

pytestmark = pytest.mark.unit


def object_schema(properties: dict[str, object]) -> dict[str, object]:
    return {
        "type": "object",
        "properties": properties,
        "required": [],
        "additionalProperties": False,
    }


def test_reserved_names_are_the_fields_of_the_envelope() -> None:
    assert sorted(RESERVED_TEMPLATE_FIELD_NAMES) == [
        "confidence",
        "description",
        "evidence",
        "key",
        "title",
    ]


@pytest.mark.parametrize("name", sorted(RESERVED_TEMPLATE_FIELD_NAMES))
def test_a_reserved_field_name_is_rejected(name: str) -> None:
    with pytest.raises(InvalidTemplateSchemaError) as error:
        validate_template_schema(object_schema({name: {"type": ["string", "null"]}}))

    assert f"`{name}`" in str(error.value)
    assert "already carries" in str(error.value)


def test_a_reserved_name_is_rejected_next_to_valid_fields() -> None:
    with pytest.raises(InvalidTemplateSchemaError) as error:
        validate_template_schema(
            object_schema(
                {
                    "code": {"type": ["string", "null"]},
                    "title": {"type": ["string", "null"]},
                }
            )
        )

    assert "`title`" in str(error.value)
    assert "`code`" not in str(error.value)


def test_every_reserved_name_is_named_in_one_rejection() -> None:
    with pytest.raises(InvalidTemplateSchemaError) as error:
        validate_template_schema(
            object_schema(
                {
                    "title": {"type": ["string", "null"]},
                    "description": {"type": ["string", "null"]},
                }
            )
        )

    message = str(error.value)
    assert "`description`" in message
    assert "`title`" in message


def test_a_name_that_only_contains_a_reserved_word_is_accepted() -> None:
    validate_template_schema(object_schema({"finding_title": {"type": ["string", "null"]}}))


def test_a_nested_object_may_declare_its_own_title() -> None:
    validate_template_schema(
        object_schema(
            {
                "vendor": {
                    "type": "object",
                    "properties": {"title": {"type": "string"}},
                    "additionalProperties": False,
                }
            }
        )
    )


def test_the_field_limit_is_still_reported() -> None:
    properties = {f"field_{index}": {"type": ["string", "null"]} for index in range(31)}

    with pytest.raises(InvalidTemplateSchemaError) as error:
        validate_template_schema(object_schema(properties))

    assert "the maximum is 30" in str(error.value)
