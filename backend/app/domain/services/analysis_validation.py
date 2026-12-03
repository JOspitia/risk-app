"""Pure validation of pipeline results against the contract and template.

The rules come from `HU-07` (CA-04, CA-05, CA-13) and the result contract:
**the client is not a trust boundary**, so everything already validated by the
browser is validated again here.

**Failures are 422.** The request is well formed; the result is invalid. Each
failure has its own domain error and semantics (`app.domain.errors`), not a
generic error.

**Messages say what failed and where.** The pattern is the item's path:
`$chunks[1].items_estructurados[0].evidence.pages`. Without that, a 422
rejection does not say which part of the result needs correction.

**The validated shape is the persisted shape.** Each chunk has its `index`,
page range, `summary`, and `items_estructurados`: the risks it produced. The
browser produces a `summary` and a list of risks per chunk; the name mapping
lives in the use case (`app.application.use_cases.documents`).
"""

from __future__ import annotations

import re
from typing import Any

from app.domain.errors import (
    InvalidAnalysisBlocksError,
    InvalidAnalysisRiskError,
    InvalidAnalysisSchemaError,
)
from app.domain.services.chunking import page_ranges

# The three confidence values allowed by the result contract.
ALLOWED_CONFIDENCE_LEVELS = frozenset({"alta", "media", "baja"})


def validate_json_schema(esquema: dict[str, Any], value: Any, path: str = "$plantilla") -> None:
    """Validate the JSON Schema subset used by extraction templates.

    The supported subset is what extraction templates use: `type` (which may
    be a list), `enum`, `const`, `properties`, `required`, `additionalProperties`,
    `items`, `minItems`, `maxItems`, `minLength`, `maxLength`, and `pattern`.

    **Not implemented** are `oneOf`, `anyOf`, and `allOf`: a template using
    them would not have those rules applied. This is a known limit of the
    supported subset, not an oversight.
    """
    type_names = esquema.get("type")
    accepted_type_names = (
        type_names if isinstance(type_names, list) else [type_names] if type_names else []
    )
    if accepted_type_names and not any(
        _matches_type_name(type_name, value) for type_name in accepted_type_names
    ):
        raise InvalidAnalysisSchemaError(
            f"{path}: item type is not permitted by the template"
        )

    if "enum" in esquema and value not in esquema["enum"]:
        raise InvalidAnalysisSchemaError(f"{path}: value is not allowed by the template")

    if "const" in esquema and value != esquema["const"]:
        raise InvalidAnalysisSchemaError(f"{path}: value is not allowed by the template")

    if isinstance(value, str):
        _validate_text(esquema, value, path)

    if isinstance(value, dict):
        properties = esquema.get("properties", {})
        for required_field in esquema.get("required", []):
            if required_field not in value:
                raise InvalidAnalysisSchemaError(f"{path}.{required_field}: required field")
        if esquema.get("additionalProperties") is False:
            unknown_fields = value.keys() - properties.keys()
            if unknown_fields:
                raise InvalidAnalysisSchemaError(
                    f"{path}.{sorted(unknown_fields)[0]}: field is not defined in the template"
                )
        for key, item in value.items():
            subschema = properties.get(key)
            if isinstance(subschema, dict):
                validate_json_schema(subschema, item, f"{path}.{key}")

    if isinstance(value, list):
        item_schema = esquema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                validate_json_schema(item_schema, item, f"{path}[{index}]")
        if "minItems" in esquema and len(value) < esquema["minItems"]:
            raise InvalidAnalysisSchemaError(
                f"{path}: contains fewer items than the permitted minimum"
            )
        if "maxItems" in esquema and len(value) > esquema["maxItems"]:
            raise InvalidAnalysisSchemaError(
                f"{path}: contains more items than the permitted maximum"
            )


def _validate_text(esquema: dict[str, Any], value: str, path: str) -> None:
    """Validate text length bounds and pattern."""
    minimum = esquema.get("minLength")
    if isinstance(minimum, int) and len(value) < minimum:
        raise InvalidAnalysisSchemaError(f"{path}: text is shorter than the allowed minimum")
    maximum = esquema.get("maxLength")
    if isinstance(maximum, int) and len(value) > maximum:
        raise InvalidAnalysisSchemaError(f"{path}: text exceeds the allowed maximum length")
    pattern = esquema.get("pattern")
    if isinstance(pattern, str) and re.fullmatch(pattern, value) is None:
        raise InvalidAnalysisSchemaError(f"{path}: text does not match the template pattern")


def _matches_type_name(type_name: str, value: Any) -> bool:
    return {
        "object": lambda: isinstance(value, dict),
        "array": lambda: isinstance(value, list),
        "string": lambda: isinstance(value, str),
        "integer": lambda: isinstance(value, int) and not isinstance(value, bool),
        "number": lambda: isinstance(value, (int, float)) and not isinstance(value, bool),
        "boolean": lambda: isinstance(value, bool),
        "null": lambda: value is None,
    }.get(type_name, lambda: False)()


def validate_risk(
    risk: Any,
    *,
    template_schema: dict[str, Any],
    allowed_pages: set[int],
    path: str,
) -> None:
    """Validate the risk wrapper and its items against the template.

    `allowed_pages` are the pages covered by the analysis: for a chunk risk,
    the pages in that chunk; for an analysis risk, the pages in all chunks
    (SP-12 and SP-13).
    """
    if not isinstance(risk, dict):
        raise InvalidAnalysisRiskError(f"{path}: risk must be an object")

    key = risk.get("key")
    if not isinstance(key, str) or not key.strip():
        raise InvalidAnalysisRiskError(f"{path}.key: risk key is required")

    for campo in ("titulo", "descripcion"):
        value = risk.get(campo)
        if not isinstance(value, str) or not value.strip():
            raise InvalidAnalysisRiskError(f"{path}.{campo}: required field")

    if risk.get("confianza") not in ALLOWED_CONFIDENCE_LEVELS:
        raise InvalidAnalysisRiskError(f"{path}.confidence: value is not allowed")

    evidence = risk.get("evidence")
    if not isinstance(evidence, dict):
        raise InvalidAnalysisRiskError(f"{path}.evidence: required field")
    pages = evidence.get("pages")
    if not isinstance(pages, list) or not pages:
        raise InvalidAnalysisRiskError(f"{path}.evidence.pages: required field")
    for page in pages:
        if not isinstance(page, int) or isinstance(page, bool):
            raise InvalidAnalysisRiskError(
                f"{path}.evidence.pages: page must be an integer"
            )
        if page not in allowed_pages:
            raise InvalidAnalysisRiskError(
                f"{path}.evidence.pages: page {page} is not covered by the analysis"
            )
    quote = evidence.get("quote")
    if not isinstance(quote, str) or not quote.strip():
        raise InvalidAnalysisRiskError(f"{path}.evidence.quote: required field")

    items = risk.get("items")
    if not isinstance(items, dict):
        raise InvalidAnalysisRiskError(f"{path}.items: required field")
    validate_json_schema(template_schema, items, f"{path}.items")


def validate_analysis_result(
    *,
    template_schema: dict[str, Any],
    total_pages: int,
    pages_per_chunk: int,
    overlap: int,
    chunks: list[dict[str, Any]],
    risks: list[dict[str, Any]],
) -> None:
    """Reject the complete result if chunks, evidence, or items are inconsistent.

    `chunks` uses the persisted shape: `index`, `pagina_inicio`, `pagina_fin`,
    `summary`, and `items_estructurados` (the chunk's risks). `risks` is the
    consolidated analysis list.
    """
    expected_ranges = page_ranges(total_pages, pages_per_chunk, overlap)
    if len(chunks) != len(expected_ranges):
        raise InvalidAnalysisBlocksError(
            f"$chunks: expected {len(expected_ranges)} chunks but received {len(chunks)}"
        )

    received_ranges: set[tuple[int, int]] = set()
    covered_pages: set[int] = set()
    for index, (chunk, esperado) in enumerate(zip(chunks, expected_ranges, strict=True)):
        rango = (chunk.get("pagina_inicio"), chunk.get("pagina_fin"))
        if chunk.get("index") != index or rango != esperado:
            raise InvalidAnalysisBlocksError(
                f"$chunks[{index}]: expected chunk {index} "
                f"(pages {esperado[0]}-{esperado[1]}) but received "
                f"(index {chunk.get('index')}, pages {rango[0]}-{rango[1]})"
            )
        received_ranges.add(esperado)
        inicio, fin = esperado
        covered_pages.update(range(inicio, fin + 1))

        if not isinstance(chunk.get("summary"), str):
            raise InvalidAnalysisBlocksError(f"$chunks[{index}].summary: must be text")

        # The chunk's structured data contains the risks it produced: each one
        # must satisfy the contract wrapper, and its `data` must satisfy the
        # template schema (CA-04 and CA-13).
        chunk_risks = chunk.get("items_estructurados")
        if not isinstance(chunk_risks, list):
            raise InvalidAnalysisBlocksError(
                f"$chunks[{index}].items_estructurados: must contain the chunk's risks"
            )
        chunk_pages = set(range(inicio, fin + 1))
        chunk_keys: set[str] = set()
        for posicion, risk in enumerate(chunk_risks):
            path = f"$chunks[{index}].items_estructurados[{posicion}]"
            validate_risk(
                risk,
                template_schema=template_schema,
                allowed_pages=chunk_pages,
                path=path,
            )
            key = str(risk["key"])
            if key in chunk_keys:
                raise InvalidAnalysisRiskError(
                    f"$chunks[{index}].items_estructurados[{posicion}]: "
                    f"key '{key}' is duplicated in the chunk"
                )
            chunk_keys.add(key)

    keys: set[str] = set()
    for index, risk in enumerate(risks):
        validate_risk(
            risk,
            template_schema=template_schema,
            allowed_pages=covered_pages,
            path=f"$risks[{index}]",
        )
        key = str(risk["key"])
        if key in keys:
            raise InvalidAnalysisRiskError(
                f"$risks[{index}]: key '{key}' already exists in the analysis"
            )
        keys.add(key)


def validate_persisted_analysis_result(
    *,
    template_schema: dict[str, Any],
    total_pages: int,
    pages_per_chunk: int,
    overlap: int,
    chunks: list[dict[str, Any]],
    risks: list[dict[str, Any]],
) -> None:
    """Validate data with the established persisted result field names.

    The persisted payload retains its established field names. This adapter
    maps those fields into the internal English model before validation.
    """
    try:
        validate_analysis_result(
        template_schema=template_schema,
        total_pages=total_pages,
        pages_per_chunk=pages_per_chunk,
        overlap=overlap,
        chunks=[
            {
                **chunk,
                "index": chunk.get("index", chunk.get("indice")),
                "summary": chunk.get("summary", chunk.get("resumen")),
                "items_estructurados": chunk.get(
                    "items_estructurados",
                    [
                        _risk_to_internal_shape(risk)
                        for risk in chunk.get("datos_estructurados", [])
                    ] if isinstance(chunk.get("datos_estructurados", []), list)
                    else chunk.get("datos_estructurados"),
                ),
            }
            for chunk in chunks
        ],
        risks=[_risk_to_internal_shape(risk) for risk in risks],
        )
    except (InvalidAnalysisBlocksError, InvalidAnalysisRiskError) as error:
        message = error.message
        message = message.replace("$chunks", "$bloques").replace(" chunk", " bloque")
        message = message.replace("$risks", "$riesgos").replace(
            ".evidence.pages", ".evidencia.paginas"
        )
        message = message.replace(".evidence.quote", ".evidencia.cita")
        raise type(error)(message) from error


def _risk_to_internal_shape(risk: dict[str, Any]) -> dict[str, Any]:
    evidence = risk.get("evidencia")
    return {
        **risk,
        "key": risk.get("key", risk.get("clave")),
        "items": risk.get("items", risk.get("datos")),
        "evidence": (
            {"pages": evidence.get("pages", evidence.get("paginas")),
             "quote": evidence.get("quote", evidence.get("cita"))}
            if isinstance(evidence, dict)
            else evidence
        ),
    }
