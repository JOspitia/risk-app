"""The sample seeder uses only fields present in the reference PDF."""

from __future__ import annotations

from scripts.seed_sample_templates import TEMPLATES, _schema

from app.domain.services.template_schema_validation import validate_template_schema


def test_five_examples_have_unique_names_and_valid_schemas() -> None:
    assert len(TEMPLATES) == 5
    assert len({template.name for template in TEMPLATES}) == 5

    for template in TEMPLATES:
        validate_template_schema(_schema(template))


def test_fields_match_the_findings_summary() -> None:
    fields = {field for template in TEMPLATES for field in template.fields}

    assert fields == {
        "codigo",
        "titulo",
        "puntaje",
        "severidad",
        "descripcion",
        "recomendacion",
    }
