"""Pure comparison of two analyses for the same document (HU-10, T2).

The comparison is **pure code**: it does not read the database, know about HTTP, or
depend on any framework. It is tested here without doubles or network access.

| Test | Covers |
|---|---|
| `test_risks_are_matched_by_key` | CA-12 |
| `test_persistent_risk_reports_whether_its_data_changed` | CA-12 |
| `test_detected_fields_are_keys_with_values` | S15 |
| `test_lost_fields_are_the_difference` | CA-07 |
| `test_different_templates_are_reported` | CA-12 |
| `test_different_documents_are_not_compared` | CA-13 |
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.domain.errors import CrossDocumentComparisonError
from app.domain.services.analysis_comparison import (
    ComparableAnalysis,
    compare_analyses,
    count_detected_fields,
)

DOCUMENT_ID = UUID("d81a0000-0000-4000-8000-000000000002")
OTHER_DOCUMENT_ID = UUID("d81a0000-0000-4000-8000-000000000009")
TEMPLATE_ID = UUID("e91a0000-0000-4000-8000-000000000003")
OTHER_TEMPLATE_ID = UUID("e91a0000-0000-4000-8000-000000000008")


def _risk(key: str, title: str = "Credential handling", **data: Any) -> dict[str, Any]:
    """Build a risk matching the result contract."""
    return {
        "key": key,
        "title": title,
        "description": "Credentials appear in plain text.",
        "data": dict(data),
        "evidence": {"pages": [2], "quote": "The keys appear in plain text."},
        "confidence": "high",
    }


def _analysis(
    risks: list[dict[str, Any]],
    *,
    document_id: UUID = DOCUMENT_ID,
    template_id: UUID = TEMPLATE_ID,
    template_version: int = 1,
) -> ComparableAnalysis:
    """Build an analysis with only the fields required for comparison."""
    return ComparableAnalysis(
        document_id=document_id,
        template_id=template_id,
        template_version=template_version,
        risks=risks,
    )


class TestMatchingByKey:
    """CA-12: compare risks individually, not just their counts."""

    def test_risks_are_matched_by_key(self) -> None:
        """`r-a` and `r-b` persist, `r-c` is new, and `r-d` disappeared."""
        previous = _analysis([_risk("r-a"), _risk("r-b"), _risk("r-d")])
        current = _analysis([_risk("r-a"), _risk("r-b"), _risk("r-c")])

        comparison = compare_analyses(previous, current)

        assert [risk.key for risk in comparison.persisting] == ["r-a", "r-b"]
        assert [risk.key for risk in comparison.new] == ["r-c"]
        assert [risk.key for risk in comparison.disappeared] == ["r-d"]

    def test_persistent_risk_reports_whether_its_data_changed(self) -> None:
        """`data_changed` compares the contents of `data`, not the key."""
        previous = _analysis([_risk("r-a", severity="High")])
        current = _analysis([_risk("r-a", severity="Low")])

        comparison = compare_analyses(previous, current)

        assert len(comparison.persisting) == 1
        assert comparison.persisting[0].data_changed is True

    def test_unchanged_risk_does_not_report_data_changes(self) -> None:
        """The same risk with the same data is not a change."""
        previous = _analysis([_risk("r-a", severity="High")])
        current = _analysis([_risk("r-a", severity="High")])

        comparison = compare_analyses(previous, current)

        assert comparison.persisting[0].data_changed is False

    def test_persistent_risk_uses_the_current_analysis_title(self) -> None:
        """The title identifies the risk in its current state."""
        previous = _analysis([_risk("r-a", title="Old title")])
        current = _analysis([_risk("r-a", title="New title")])

        comparison = compare_analyses(previous, current)

        assert comparison.persisting[0].title == "New title"


class TestDetectedFields:
    """S15: detected fields are keys in `data` with non-null values."""

    def test_detected_fields_are_keys_with_values(self) -> None:
        """A key without a value (`null`) does not count as a detected field."""
        risks = [
            _risk("r-a", severity="High", category="Security"),
            _risk("r-b", severity=None, category="Security"),
            _risk("r-c", severity="Low"),
        ]

        assert count_detected_fields(risks) == 2

    def test_analysis_without_risks_has_no_detected_fields(self) -> None:
        """No risks means no fields: the count is zero, not an error."""
        assert count_detected_fields([]) == 0

    def test_lost_fields_are_the_difference(self) -> None:
        """`lost_fields` is the number of fields missing from the new analysis."""
        previous = _analysis(
            [
                _risk("r-a", severity="High", category="Security", impact="High"),
                _risk("r-b", severity="Low", category="Process"),
            ]
        )
        current = _analysis([_risk("r-a", severity="High", category="Security")])

        comparison = compare_analyses(previous, current)

        assert comparison.previous_fields == 3
        assert comparison.current_fields == 2
        assert comparison.lost_fields == 1

    def test_new_analysis_with_more_fields_reports_no_lost_fields(self) -> None:
        """EC-04: if the new result has more fields, none were lost."""
        previous = _analysis([_risk("r-a", severity="High")])
        current = _analysis([_risk("r-a", severity="High", category="Security")])

        comparison = compare_analyses(previous, current)

        assert comparison.lost_fields == 0


class TestDifferentTemplates:
    """CA-12: report when the templates differ."""

    def test_different_templates_are_reported(self) -> None:
        """A different template ID means the extraction criteria changed."""
        previous = _analysis([_risk("r-a")], template_id=TEMPLATE_ID)
        current = _analysis([_risk("r-a")], template_id=OTHER_TEMPLATE_ID)

        comparison = compare_analyses(previous, current)

        assert comparison.different_templates is True

    def test_changing_only_the_version_counts_as_a_different_template(self) -> None:
        """The version is part of the template, so a new version is different."""
        previous = _analysis([_risk("r-a")], template_version=1)
        current = _analysis([_risk("r-a")], template_version=2)

        comparison = compare_analyses(previous, current)

        assert comparison.different_templates is True

    def test_same_template_is_not_reported_as_different(self) -> None:
        """The same template and version require no warning."""
        previous = _analysis([_risk("r-a")])
        current = _analysis([_risk("r-a")])

        comparison = compare_analyses(previous, current)

        assert comparison.different_templates is False


class TestKeysAcrossDocuments:
    """CA-13: a key is opaque and only meaningful within its analysis."""

    def test_analyses_from_different_documents_are_not_compared(self) -> None:
        """Comparing analyses from two documents is an error, not a diff."""
        previous = _analysis([_risk("r-a")], document_id=DOCUMENT_ID)
        current = _analysis([_risk("r-a")], document_id=OTHER_DOCUMENT_ID)

        with pytest.raises(CrossDocumentComparisonError) as exception:
            compare_analyses(previous, current)

        assert exception.value.http_status == 422
        assert exception.value.code == "cross_document_comparison"
