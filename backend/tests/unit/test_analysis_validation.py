"""Pure validation of analysis results (HU-07, T1).

The use case calls this function before persistence: the client is not a trust
boundary (CA-05). Each rule is tested with its domain error. Every rejection is
**422**: the request is well-formed, but its result is invalid (SP-06, SP-07,
SP-11, SP-12, and SP-13).
"""

from copy import deepcopy

import pytest

from app.domain.errors import InvalidAnalysisError
from app.domain.services.analysis_validation import validate_analysis_result

pytestmark = pytest.mark.unit

SCHEMA = {
    "type": "object",
    "properties": {"category": {"type": ["string", "null"]}},
    "required": ["category"],
    "additionalProperties": False,
}


def result() -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Return blocks and risks that conform to the test schema."""
    chunks: list[dict[str, object]] = [
        {
            "index": 0,
            "start_page": 1,
            "end_page": 2,
            "summary": "The first chunk.",
            "structured_data": [
                {
                    "key": "r-1",
                    "title": "Finding",
                    "description": "Verifiable description",
                    "data": {"category": "operational"},
                    "evidence": {"pages": [2], "quote": "Literal quote"},
                    "confidence": "high",
                }
            ],
        },
        {
            "index": 1,
            "start_page": 2,
            "end_page": 3,
            "summary": "The second chunk.",
            "structured_data": [],
        },
    ]
    risks: list[dict[str, object]] = [
        {
            "key": "risk-1",
            "title": "Finding",
            "description": "Verifiable description",
            "data": {"category": "operational"},
            "evidence": {"pages": [2], "quote": "Literal quote"},
            "confidence": "high",
        }
    ]
    return chunks, risks


def validate(chunks: list[dict[str, object]], risks: list[dict[str, object]]) -> None:
    """Validate the data using this test's pagination parameters."""
    validate_analysis_result(
        template_schema=SCHEMA,
        total_pages=3,
        pages_per_chunk=2,
        overlap=1,
        chunks=chunks,
        risks=risks,
    )


def test_accepts_result_matching_template_and_ranges() -> None:
    """Accept results that satisfy the schema and cover the expected ranges."""
    chunks, risks = result()
    validate(chunks, risks)


@pytest.mark.parametrize(
    "mutate",
    [
        # The block does not conform to the template schema (CA-04).
        lambda chunks, _risks: chunks[0]["structured_data"][0].update(data={"invented_field": "x"}),
        # The block range does not match the chunking output (SP-07).
        lambda chunks, _risks: chunks[1].update(start_page=3),
        # Blocks are missing (SP-06).
        lambda chunks, _risks: chunks.pop(),
        # The evidence cites a page not covered by any block (SP-13).
        lambda _blocks, risks: risks[0].update(evidence={"pages": [4], "quote": "Quote"}),
        # The key is duplicated (SP-11).
        lambda _blocks, risks: risks.append(deepcopy(risks[0])),
        # The data type does not match the template.
        lambda _blocks, risks: risks[0].update(data={"category": True}),
        # An empty citation is not evidence.
        lambda _blocks, risks: risks[0].update(evidence={"pages": [2], "quote": " "}),
        # The block has no summary (D15).
        lambda chunks, _risks: chunks[0].update(summary=42),
        # The block has no summary at all.
        lambda chunks, _risks: chunks[0].pop("summary"),
        # Confidence is outside the contract (CA-13).
        lambda _blocks, risks: risks[0].update(confidence="very_high"),
        # Empty key.
        lambda _blocks, risks: risks[0].update(key=" "),
        # Evidence has no pages.
        lambda _blocks, risks: risks[0].update(evidence={"pages": [], "quote": "Quote"}),
        # The block data is not a list of risks.
        lambda chunks, _risks: chunks[0].update(structured_data={}),
    ],
)
def test_rejects_inconsistent_outputs(mutate) -> None:
    """Reject each mutation that violates an analysis result rule."""
    chunks, risks = result()
    mutate(chunks, risks)
    with pytest.raises(InvalidAnalysisError):
        validate(chunks, risks)


def test_every_rejection_is_422() -> None:
    """CA-04 and CA-05: rejection uses 422, not 400 or 500."""
    chunks, risks = result()
    risks[0].update(evidence={"pages": [4], "quote": "Quote"})

    with pytest.raises(InvalidAnalysisError) as exception:
        validate(chunks, risks)

    assert exception.value.http_status == 422
    assert exception.value.code == "invalid_analysis_risk"


def test_rejection_says_what_failed_and_where() -> None:
    """The message includes the data path; otherwise, 422 does not say what to fix."""
    chunks, risks = result()
    risks[0].update(evidence={"pages": [4], "quote": "Quote"})

    with pytest.raises(InvalidAnalysisError) as exception:
        validate(chunks, risks)

    assert "$risks[0].evidence.pages" in str(exception.value)


def test_block_count_reports_expected_number() -> None:
    """SP-06: the rejection reports the expected and received block counts."""
    chunks, risks = result()
    chunks.pop()

    with pytest.raises(InvalidAnalysisError) as exception:
        validate(chunks, risks)

    assert exception.value.code == "invalid_analysis_chunks"
    assert "1" in str(exception.value)


def test_schema_applies_enum_and_type_as_list() -> None:
    """D16: `enum` and `type` as a list are part of the supported subset."""
    schema = {
        "type": "object",
        "properties": {
            "category": {"type": ["string", "null"], "enum": ["operational", "technical"]},
        },
        "required": ["category"],
        "additionalProperties": False,
    }
    chunks, risks = result()
    risk = risks[0]
    risk["data"] = {"category": "other"}
    chunks[0]["structured_data"][0]["data"] = {"category": "other"}

    with pytest.raises(InvalidAnalysisError):
        validate_analysis_result(
            template_schema=schema,
            total_pages=3,
            pages_per_chunk=2,
            overlap=1,
            chunks=chunks,
            risks=risks,
        )

    # `null` is in the type list, but the enum does not allow it: the enum
    # takes precedence. A template that allows null must include it in the enum.
    risk["data"] = {"category": None}
    chunks[0]["structured_data"][0]["data"] = {"category": None}
    with pytest.raises(InvalidAnalysisError):
        validate_analysis_result(
            template_schema=schema,
            total_pages=3,
            pages_per_chunk=2,
            overlap=1,
            chunks=chunks,
            risks=risks,
        )

    risk["data"] = {"category": "operational"}
    chunks[0]["structured_data"][0]["data"] = {"category": "operational"}
    validate_analysis_result(
        template_schema=schema,
        total_pages=3,
        pages_per_chunk=2,
        overlap=1,
        chunks=chunks,
        risks=risks,
    )


def test_schema_applies_string_constraints() -> None:
    """D16: the JSON Schema subset supports string length and pattern constraints."""
    schema = {
        "type": "object",
        "properties": {
            "code": {"type": "string", "minLength": 3, "maxLength": 5},
            "reference": {"type": "string", "pattern": "[A-Z]{3}-[0-9]{2}"},
        },
        "required": ["code", "reference"],
        "additionalProperties": False,
    }
    chunks, risks = result()
    risk = risks[0]
    risk["data"] = {"code": "AB", "reference": "ABC-01"}
    chunks[0]["structured_data"][0]["data"] = {"code": "AB", "reference": "ABC-01"}

    with pytest.raises(InvalidAnalysisError):
        validate_analysis_result(
            template_schema=schema,
            total_pages=3,
            pages_per_chunk=2,
            overlap=1,
            chunks=chunks,
            risks=risks,
        )

    risk["data"] = {"code": "ABCD", "reference": "abc-01"}
    chunks[0]["structured_data"][0]["data"] = {"code": "ABCD", "reference": "abc-01"}
    with pytest.raises(InvalidAnalysisError):
        validate_analysis_result(
            template_schema=schema,
            total_pages=3,
            pages_per_chunk=2,
            overlap=1,
            chunks=chunks,
            risks=risks,
        )

    risk["data"] = {"code": "ABCD", "reference": "ABC-01"}
    chunks[0]["structured_data"][0]["data"] = {"code": "ABCD", "reference": "ABC-01"}
    validate_analysis_result(
        template_schema=schema,
        total_pages=3,
        pages_per_chunk=2,
        overlap=1,
        chunks=chunks,
        risks=risks,
    )
