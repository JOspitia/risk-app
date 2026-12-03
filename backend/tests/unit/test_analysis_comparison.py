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
    contar_campos_detectados,
)

DOCUMENT_ID = UUID("d81a0000-0000-4000-8000-000000000002")
OTHER_DOCUMENT_ID = UUID("d81a0000-0000-4000-8000-000000000009")
TEMPLATE_ID = UUID("e91a0000-0000-4000-8000-000000000003")
OTHER_TEMPLATE_ID = UUID("e91a0000-0000-4000-8000-000000000008")


def _risk(clave: str, titulo: str = "Credential handling", **data: Any) -> dict[str, Any]:
    """Build a risk matching the result contract."""
    return {
        "clave": clave,
        "titulo": titulo,
        "descripcion": "Credentials appear in plain text.",
        "datos": dict(data),
        "evidencia": {"paginas": [2], "cita": "The keys appear in plain text."},
        "confianza": "alta",
    }


def _analysis(
    risks: list[dict[str, Any]],
    *,
    documento_id: UUID = DOCUMENT_ID,
    plantilla_id: UUID = TEMPLATE_ID,
    plantilla_version: int = 1,
) -> ComparableAnalysis:
    """Build an analysis with only the fields required for comparison."""
    return ComparableAnalysis(
        document_id=documento_id,
        plantilla_id=plantilla_id,
        plantilla_version=plantilla_version,
        risks=risks,
    )


class TestMatchingByKey:
    """CA-12: compare risks individually, not just their counts."""

    def test_risks_are_matched_by_key(self) -> None:
        """`r-a` and `r-b` persist, `r-c` is new, and `r-d` disappeared."""
        previous = _analysis([_risk("r-a"), _risk("r-b"), _risk("r-d")])
        current = _analysis([_risk("r-a"), _risk("r-b"), _risk("r-c")])

        comparison = compare_analyses(previous, current)

        assert [risk.key for risk in comparison.persisten] == ["r-a", "r-b"]
        assert [risk.key for risk in comparison.nuevos] == ["r-c"]
        assert [risk.key for risk in comparison.desaparecidos] == ["r-d"]

    def test_persistent_risk_reports_whether_its_data_changed(self) -> None:
        """`datos_cambiaron` compares the contents of `datos`, not the key."""
        previous = _analysis([_risk("r-a", severidad="Alta")])
        current = _analysis([_risk("r-a", severidad="Baja")])

        comparison = compare_analyses(previous, current)

        assert len(comparison.persisten) == 1
        assert comparison.persisten[0].datos_cambiaron is True

    def test_unchanged_risk_does_not_report_data_changes(self) -> None:
        """The same risk with the same data is not a change."""
        previous = _analysis([_risk("r-a", severidad="Alta")])
        current = _analysis([_risk("r-a", severidad="Alta")])

        comparison = compare_analyses(previous, current)

        assert comparison.persisten[0].datos_cambiaron is False

    def test_persistent_risk_uses_the_current_analysis_title(self) -> None:
        """The title identifies the risk in its current state."""
        previous = _analysis([_risk("r-a", titulo="Titulo viejo")])
        current = _analysis([_risk("r-a", titulo="New title")])

        comparison = compare_analyses(previous, current)

        assert comparison.persisten[0].titulo == "New title"


class TestDetectedFields:
    """S15: detected fields are keys in `datos` with non-null values."""

    def test_detected_fields_are_keys_with_values(self) -> None:
        """A key without a value (`null`) does not count as a detected field."""
        risks = [
            _risk("r-a", severidad="Alta", categoria="Seguridad"),
            _risk("r-b", severidad=None, categoria="Seguridad"),
            _risk("r-c", severidad="Baja"),
        ]

        assert contar_campos_detectados(risks) == 2

    def test_analysis_without_risks_has_no_detected_fields(self) -> None:
        """No risks means no fields: the count is zero, not an error."""
        assert contar_campos_detectados([]) == 0

    def test_lost_fields_are_the_difference(self) -> None:
        """`campos_perdidos` is the number of fields missing from the new analysis."""
        previous = _analysis(
            [
                _risk("r-a", severidad="Alta", categoria="Seguridad", impacto="Alto"),
                _risk("r-b", severidad="Baja", categoria="Proceso"),
            ]
        )
        current = _analysis([_risk("r-a", severidad="Alta", categoria="Seguridad")])

        comparison = compare_analyses(previous, current)

        assert comparison.campos_anterior == 3
        assert comparison.campos_actual == 2
        assert comparison.campos_perdidos == 1

    def test_new_analysis_with_more_fields_reports_no_lost_fields(self) -> None:
        """EC-04: if the new result has more fields, none were lost."""
        previous = _analysis([_risk("r-a", severidad="Alta")])
        current = _analysis([_risk("r-a", severidad="Alta", categoria="Seguridad")])

        comparison = compare_analyses(previous, current)

        assert comparison.campos_perdidos == 0


class TestDifferentTemplates:
    """CA-12: report when the templates differ."""

    def test_different_templates_are_reported(self) -> None:
        """A different template ID means the extraction criteria changed."""
        previous = _analysis([_risk("r-a")], plantilla_id=TEMPLATE_ID)
        current = _analysis([_risk("r-a")], plantilla_id=OTHER_TEMPLATE_ID)

        comparison = compare_analyses(previous, current)

        assert comparison.plantillas_distintas is True

    def test_changing_only_the_version_counts_as_a_different_template(self) -> None:
        """The version is part of the template, so a new version is different."""
        previous = _analysis([_risk("r-a")], plantilla_version=1)
        current = _analysis([_risk("r-a")], plantilla_version=2)

        comparison = compare_analyses(previous, current)

        assert comparison.plantillas_distintas is True

    def test_same_template_is_not_reported_as_different(self) -> None:
        """The same template and version require no warning."""
        previous = _analysis([_risk("r-a")])
        current = _analysis([_risk("r-a")])

        comparison = compare_analyses(previous, current)

        assert comparison.plantillas_distintas is False


class TestKeysAcrossDocuments:
    """CA-13: a key is opaque and only meaningful within its analysis."""

    def test_analyses_from_different_documents_are_not_compared(self) -> None:
        """Comparing analyses from two documents is an error, not a diff."""
        previous = _analysis([_risk("r-a")], documento_id=DOCUMENT_ID)
        current = _analysis([_risk("r-a")], documento_id=OTHER_DOCUMENT_ID)

        with pytest.raises(CrossDocumentComparisonError) as exception:
            compare_analyses(previous, current)

        assert exception.value.http_status == 422
        assert exception.value.code == "cross_document_comparison"
