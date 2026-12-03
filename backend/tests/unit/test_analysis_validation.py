"""Pure validation of analysis results (HU-07, T1).

The use case calls this function before persistence: the client is not a trust
boundary (CA-05). Each rule is tested with its domain error. Every rejection is
**422**: the request is well-formed, but its result is invalid (SP-06, SP-07,
SP-11, SP-12, and SP-13).
"""

from copy import deepcopy

import pytest

from app.domain.errors import InvalidAnalysisError
from app.domain.services.analysis_validation import validate_persisted_analysis_result

pytestmark = pytest.mark.unit

ESQUEMA = {
    "type": "object",
    "properties": {"categoria": {"type": ["string", "null"]}},
    "required": ["categoria"],
    "additionalProperties": False,
}


def result() -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Return blocks and risks that conform to the test schema."""
    chunks: list[dict[str, object]] = [
        {
            "indice": 0,
            "pagina_inicio": 1,
            "pagina_fin": 2,
            "resumen": "The first chunk.",
            "datos_estructurados": [
                {
                    "clave": "r-1",
                    "titulo": "Finding",
                    "descripcion": "Verifiable description",
                    "datos": {"categoria": "operativo"},
                    "evidencia": {"paginas": [2], "cita": "Literal quote"},
                    "confianza": "alta",
                }
            ],
        },
        {
            "indice": 1,
            "pagina_inicio": 2,
            "pagina_fin": 3,
            "resumen": "The second chunk.",
            "datos_estructurados": [],
        },
    ]
    risks: list[dict[str, object]] = [
        {
            "clave": "riesgo-1",
            "titulo": "Finding",
            "descripcion": "Verifiable description",
            "datos": {"categoria": "operativo"},
            "evidencia": {"paginas": [2], "cita": "Literal quote"},
            "confianza": "alta",
        }
    ]
    return chunks, risks


def validar(chunks: list[dict[str, object]], risks: list[dict[str, object]]) -> None:
    """Validate the data using this test's pagination parameters."""
    validate_persisted_analysis_result(
        template_schema=ESQUEMA,
        total_pages=3,
        pages_per_chunk=2,
        overlap=1,
        chunks=chunks,
        risks=risks,
    )


def test_accepts_result_matching_template_and_ranges() -> None:
    """Accept results that satisfy the schema and cover the expected ranges."""
    chunks, risks = result()
    validar(chunks, risks)


@pytest.mark.parametrize(
    "mutar",
    [
        # The block does not conform to the template schema (CA-04).
        lambda chunks, _riesgos: chunks[0]["datos_estructurados"][0].update(
            data={"campo_inventado": "x"}
        ),
        # The block range does not match the chunking output (SP-07).
        lambda chunks, _riesgos: chunks[1].update(pagina_inicio=3),
        # Blocks are missing (SP-06).
        lambda chunks, _riesgos: chunks.pop(),
        # The evidence cites a page not covered by any block (SP-13).
        lambda _bloques, risks: risks[0].update(evidencia={"paginas": [4], "cita": "Quote"}),
        # The key is duplicated (SP-11).
        lambda _bloques, risks: risks.append(deepcopy(risks[0])),
        # The data type does not match the template.
        lambda _bloques, risks: risks[0].update(data={"categoria": True}),
        # An empty citation is not evidence.
        lambda _bloques, risks: risks[0].update(evidencia={"paginas": [2], "cita": " "}),
        # The block has no summary (D15).
        lambda chunks, _riesgos: chunks[0].update(resumen=42),
        # The block has no summary at all.
        lambda chunks, _riesgos: chunks[0].pop("resumen"),
        # Confidence is outside the contract (CA-13).
        lambda _bloques, risks: risks[0].update(confianza="altisima"),
        # Empty key.
        lambda _bloques, risks: risks[0].update(clave=" "),
        # Evidence has no pages.
        lambda _bloques, risks: risks[0].update(evidencia={"paginas": [], "cita": "Quote"}),
        # The block data is not a list of risks.
        lambda chunks, _riesgos: chunks[0].update(datos_estructurados={}),
    ],
)
def test_rejects_inconsistent_outputs(mutar) -> None:
    """Reject each mutation that violates an analysis result rule."""
    chunks, risks = result()
    mutar(chunks, risks)
    with pytest.raises(InvalidAnalysisError):
        validar(chunks, risks)


def test_every_rejection_is_422() -> None:
    """CA-04 and CA-05: rejection uses 422, not 400 or 500."""
    chunks, risks = result()
    risks[0].update(evidencia={"paginas": [4], "cita": "Quote"})

    with pytest.raises(InvalidAnalysisError) as excepcion:
        validar(chunks, risks)

    assert excepcion.value.http_status == 422
    assert excepcion.value.code == "invalid_analysis_risk"


def test_rejection_says_what_failed_and_where() -> None:
    """The message includes the data path; otherwise, 422 does not say what to fix."""
    chunks, risks = result()
    risks[0].update(evidencia={"paginas": [4], "cita": "Quote"})

    with pytest.raises(InvalidAnalysisError) as excepcion:
        validar(chunks, risks)

    assert "$riesgos[0].evidencia.paginas" in str(excepcion.value)


def test_block_count_reports_expected_number() -> None:
    """SP-06: the rejection reports the expected and received block counts."""
    chunks, risks = result()
    chunks.pop()

    with pytest.raises(InvalidAnalysisError) as excepcion:
        validar(chunks, risks)

    assert excepcion.value.code == "invalid_analysis_chunks"
    assert "1" in str(excepcion.value)


def test_schema_applies_enum_and_type_as_list() -> None:
    """D16: `enum` and `type` as a list are part of the supported subset."""
    esquema = {
        "type": "object",
        "properties": {
            "categoria": {"type": ["string", "null"], "enum": ["operativo", "tecnico"]},
        },
        "required": ["categoria"],
        "additionalProperties": False,
    }
    chunks, risks = result()
    risk = risks[0]
    risk["datos"] = {"categoria": "otro"}
    chunks[0]["datos_estructurados"][0]["datos"] = {"categoria": "otro"}

    with pytest.raises(InvalidAnalysisError):
        validate_persisted_analysis_result(
            template_schema=esquema,
            total_pages=3,
            pages_per_chunk=2,
            overlap=1,
            chunks=chunks,
            risks=risks,
        )

    # `null` is in the type list, but the enum does not allow it: the enum
    # takes precedence. A template that allows null must include it in the enum.
    risk["datos"] = {"categoria": None}
    chunks[0]["datos_estructurados"][0]["datos"] = {"categoria": None}
    with pytest.raises(InvalidAnalysisError):
        validate_persisted_analysis_result(
            template_schema=esquema,
            total_pages=3,
            pages_per_chunk=2,
            overlap=1,
            chunks=chunks,
            risks=risks,
        )

    risk["datos"] = {"categoria": "operativo"}
    chunks[0]["datos_estructurados"][0]["datos"] = {"categoria": "operativo"}
    validate_persisted_analysis_result(
        template_schema=esquema,
        total_pages=3,
        pages_per_chunk=2,
        overlap=1,
        chunks=chunks,
        risks=risks,
    )


def test_schema_applies_string_constraints() -> None:
    """D16: the JSON Schema subset supports string length and pattern constraints."""
    esquema = {
        "type": "object",
        "properties": {
            "codigo": {"type": "string", "minLength": 3, "maxLength": 5},
            "referencia": {"type": "string", "pattern": "[A-Z]{3}-[0-9]{2}"},
        },
        "required": ["codigo", "referencia"],
        "additionalProperties": False,
    }
    chunks, risks = result()
    risk = risks[0]
    risk["datos"] = {"codigo": "AB", "referencia": "ABC-01"}
    chunks[0]["datos_estructurados"][0]["datos"] = {"codigo": "AB", "referencia": "ABC-01"}

    with pytest.raises(InvalidAnalysisError):
        validate_persisted_analysis_result(
            template_schema=esquema,
            total_pages=3,
            pages_per_chunk=2,
            overlap=1,
            chunks=chunks,
            risks=risks,
        )

    risk["datos"] = {"codigo": "ABCD", "referencia": "abc-01"}
    chunks[0]["datos_estructurados"][0]["datos"] = {"codigo": "ABCD", "referencia": "abc-01"}
    with pytest.raises(InvalidAnalysisError):
        validate_persisted_analysis_result(
            template_schema=esquema,
            total_pages=3,
            pages_per_chunk=2,
            overlap=1,
            chunks=chunks,
            risks=risks,
        )

    risk["datos"] = {"codigo": "ABCD", "referencia": "ABC-01"}
    chunks[0]["datos_estructurados"][0]["datos"] = {"codigo": "ABCD", "referencia": "ABC-01"}
    validate_persisted_analysis_result(
        template_schema=esquema,
        total_pages=3,
        pages_per_chunk=2,
        overlap=1,
        chunks=chunks,
        risks=risks,
    )
