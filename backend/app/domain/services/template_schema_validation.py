"""Validate a template **schema** against the subset supported by the engine.

This validates the **schema** declared by the template, not an analysis result.
`app.domain.services.analysis_validation` checks a value against a schema;
this module checks a schema against what the engine understands.

**The engine is not a complete JSON Schema interpreter.** Constrained
generation uses XGrammar, which supports a limited subset (`SKILL.md` 10.3).
A template using `oneOf` is not a later runtime failure: it is a template that
**cannot be saved**, and the backend reports this when it is saved (SP-03),
not after the model has already failed.

**The supported subset** is defined in `SKILL.md` 10.3:

| Supported | Avoid |
|---|---|
| `type` (text or a list of texts) | `oneOf`, `anyOf`, `allOf`, `not` |
| `properties`, `required` | `patternProperties`, `dependentSchemas` |
| `items`, `enum` | `if` / `then` / `else` |
| `additionalProperties: false` | any other key |
| `description` | |

The rejection **names the construct** and **where it occurs**: "construct
`oneOf` is not supported, in `properties.amount`". A 422 that only says
"invalid" does not explain what to fix.

**Traversal is recursive.** Prohibited constructs are also detected inside
`properties`, `items`, and nested `properties`: a `oneOf` hidden in an object
field is just as incompatible with the engine.

**A field cannot repeat the envelope.** The schema describes the `data` object
of a finding, so a top-level field named `key`, `title`, `description`,
`evidence`, or `confidence` is rejected: the model is asked for something the
response already carries, returns an empty `data`, and the analysis extracts
nothing. A nested object may still declare its own `title`.

**This module is pure**: it imports no external infrastructure, reads no
database, and knows no engine implementation. It only applies the rules.
"""

from __future__ import annotations

from typing import Any

from app.domain.errors import (
    InvalidAnalysisSchemaError,
    InvalidTemplateInstructionError,
    InvalidTemplateSchemaError,
)
from app.domain.services.analysis_validation import validate_json_schema

# Types supported by the engine. **This is not a duplicate**: the rule lives in
# `analysis_validation`, which validates analysis results against the same
# schema. This module consults it (see `_type_is_supported`), so the two must
# remain in sync.
#
# Each type's sample value is passed to the validator to ask "does this type
# work?" A type rejected by the validator is not supported by the engine.
SAMPLE_VALUES_BY_TYPE: dict[str, Any] = {
    "object": {},
    "array": [],
    "string": "",
    "integer": 0,
    "number": 0.0,
    "boolean": False,
    "null": None,
}

# Keys interpreted by the engine. Unknown keys are not silently ignored: return
# a 422 that identifies the unsupported key.
ALLOWED_SCHEMA_KEYS = frozenset(
    {
        "type",
        "properties",
        "required",
        "items",
        "enum",
        "additionalProperties",
        "description",
    }
)

# Constructs the engine does **not** interpret. Each is identified in the
# rejection; these are prohibited by the user story (SP-03).
DISALLOWED_SCHEMA_CONSTRUCTS = frozenset(
    {
        "oneOf",
        "anyOf",
        "allOf",
        "not",
        "patternProperties",
        "dependentSchemas",
        "if",
        "then",
        "else",
    }
)

# Maximum number of top-level template fields.
#
# `[PROPOSED]` in HU-11 (section 4, "Variables and configuration"): the client
# has not confirmed it yet. It is applied as a **domain constant** in the
# meantime because a security limit must not remain unenforced.
MAX_TEMPLATE_FIELDS = 30

# Maximum number of characters in a template instruction.
#
# `[PROPOSED]` in HU-11 (section 4): the client has not confirmed it yet. It is
# applied as a **domain constant** in the meantime. The instruction is sent with
# every prompt, so its length is limited.
MAX_TEMPLATE_INSTRUCTION_LENGTH = 4000

# Field names the pipeline envelope already carries for every finding.
#
# A template schema describes the `data` object of a finding inside the fixed
# envelope `{summary, risks[{key, title, description, data, evidence,
# confidence}]}`, so a field with one of these names asks the model for
# something the response already has: the model returns an empty `data` and the
# analysis extracts nothing. That is how the first sample seeder failed, and a
# client-side check alone can be bypassed from the advanced mode or through the
# API, so the rule lives here.
#
# Only the **top level** of the schema is checked: a nested object may
# legitimately declare its own `title`.
RESERVED_TEMPLATE_FIELD_NAMES = frozenset({"key", "title", "description", "evidence", "confidence"})


def validate_template_schema(schema: Any) -> None:
    """Validate a template schema against the subset supported by the engine.

    Raises `InvalidTemplateSchemaError` (422) with details identifying
    **what** is unsupported and **where**. Returns normally when the schema is valid.
    """
    if not isinstance(schema, dict):
        raise InvalidTemplateSchemaError("The schema must be a JSON object")

    _validate_node(schema, "")

    # A template schema describes **one object**: the risk fields requested
    # from the model. An empty schema is valid (CE-03), but it must still be an
    # object schema.
    if "object" not in _schema_types(schema) and "properties" not in schema:
        raise InvalidTemplateSchemaError(
            'The schema must describe an object: `type: "object"` or include `properties`'
        )

    fields = schema.get("properties")
    if isinstance(fields, dict):
        if len(fields) > MAX_TEMPLATE_FIELDS:
            raise InvalidTemplateSchemaError(
                f"The schema defines {len(fields)} fields; the maximum is {MAX_TEMPLATE_FIELDS}"
            )
        reserved = sorted(name for name in fields if name in RESERVED_TEMPLATE_FIELD_NAMES)
        if reserved:
            names = ", ".join(f"`{name}`" for name in reserved)
            raise InvalidTemplateSchemaError(
                f"The schema cannot declare {names}: every finding already carries that "
                "field, so the analysis would extract nothing. Rename the field."
            )


def validate_template_instruction(instruction: Any) -> None:
    """Validate a template instruction (SP-05).

    The instruction is sent as-is in the prompt: it is content, not code
    (CE-06), so its language and style are not validated. Only its length is
    constrained.
    """
    if not isinstance(instruction, str):
        raise InvalidTemplateInstructionError("The instruction must be text")
    if len(instruction) > MAX_TEMPLATE_INSTRUCTION_LENGTH:
        raise InvalidTemplateInstructionError(
            f"The instruction cannot exceed {MAX_TEMPLATE_INSTRUCTION_LENGTH} characters"
        )


def _validate_node(node: Any, path: str) -> None:
    """Validate a schema node and recursively validate its descendants."""
    if not isinstance(node, dict):
        raise InvalidTemplateSchemaError(
            f"The value of `{path or 'the schema'}` must be a JSON object"
        )

    for key in node:
        if key in DISALLOWED_SCHEMA_CONSTRUCTS:
            raise InvalidTemplateSchemaError(
                f"The construct `{key}` is not supported{_at_path(path)}"
            )
        if key not in ALLOWED_SCHEMA_KEYS:
            raise InvalidTemplateSchemaError(f"The key `{key}` is not supported{_at_path(path)}")

    if "type" in node:
        _validate_type_names(node["type"], path)
    if "properties" in node:
        _validate_properties(node["properties"], path)
    if "items" in node:
        _validate_node(node["items"], f"{path}.items" if path else "items")
    if "required" in node:
        _validate_required_fields(node["required"], node.get("properties"), path)
    if "enum" in node:
        _validate_enum(node["enum"], path)
    if "additionalProperties" in node and node["additionalProperties"] is not False:
        raise InvalidTemplateSchemaError(
            f"The value of `additionalProperties` must be `false`{_at_path(path)}"
        )
    if "description" in node and not isinstance(node["description"], str):
        raise InvalidTemplateSchemaError(f"`description` must be text{_at_path(path)}")


def _validate_type_names(value: Any, path: str) -> None:
    """`type` is a string or a list of strings, and each value must be supported."""
    if isinstance(value, str):
        type_names = [value]
    elif isinstance(value, list) and all(isinstance(type_name, str) for type_name in value):
        type_names = list(value)
    else:
        raise InvalidTemplateSchemaError(
            f"`type` must be a string or a list of strings{_at_path(path)}"
        )
    for type_name in type_names:
        if not _is_supported_type_name(type_name):
            raise InvalidTemplateSchemaError(
                f"The type `{type_name}` is not supported{_at_path(path)}"
            )


def _is_supported_type_name(type_name: str) -> bool:
    """Return whether the engine supports this type name.

    The rule is **not duplicated**: ask the same validator that checks
    analysis results (`analysis_validation`) using a sample value for the type
    name. If that validator rejects it, the type name is unsupported. This
    keeps template schema validation aligned with result validation.
    """
    if type_name not in SAMPLE_VALUES_BY_TYPE:
        return False
    try:
        validate_json_schema({"type": type_name}, SAMPLE_VALUES_BY_TYPE[type_name])
    except InvalidAnalysisSchemaError:
        return False
    return True


def _schema_types(schema: dict[str, Any]) -> list[str]:
    """Return the type names declared in the schema as a list of strings."""
    value = schema.get("type")
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [type_name for type_name in value if isinstance(type_name, str)]
    return []


def _validate_properties(value: Any, path: str) -> None:
    """`properties` is a name-to-schema map; validate each schema."""
    if not isinstance(value, dict):
        raise InvalidTemplateSchemaError(f"`properties` must be a JSON object{_at_path(path)}")
    for name, subschema in value.items():
        _validate_node(subschema, f"{path}.properties.{name}" if path else f"properties.{name}")


def _validate_required_fields(value: Any, properties: Any, path: str) -> None:
    """`required` names fields that the schema must declare.

    This matches the semantics that `analysis_validation` applies to values: a
    required field not declared by the schema cannot be satisfied. With
    `additionalProperties: false`, the engine would reject **all** constrained
    generation.
    """
    if not isinstance(value, list) or not all(isinstance(name, str) for name in value):
        raise InvalidTemplateSchemaError(f"`required` must be a list of names{_at_path(path)}")
    declared = set(properties) if isinstance(properties, dict) else set()
    for name in value:
        if name not in declared:
            raise InvalidTemplateSchemaError(
                f"Required field `{name}` is not declared in `properties`{_at_path(path)}"
            )


def _validate_enum(value: Any, path: str) -> None:
    """`enum` is a non-empty list of allowed values."""
    if not isinstance(value, list) or not value:
        raise InvalidTemplateSchemaError(
            f"`enum` must be a list with at least one value{_at_path(path)}"
        )


def _at_path(path: str) -> str:
    """Return the part of the message that identifies **where** the problem is."""
    return f", in `{path}`" if path else ""
