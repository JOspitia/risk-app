"""The repair inserts a corrected version, and only for rows the seeder wrote."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest
from scripts import repair_sample_templates as repair
from scripts.repair_sample_templates import (
    DEFECTIVE_FIELDS,
    DEFECTIVE_INSTRUCTION,
    decide_repair,
    defective_instruction,
    defective_schema,
)
from scripts.seed_sample_templates import (
    TEMPLATES,
    SampleTemplate,
    build_instruction,
    build_schema,
    sample_template_id,
)

ORGANIZATION_ID = "6f1b7a4e-0f0a-4a2f-9a4e-2b7a1c9d3e5f"


def seeded_row(template: SampleTemplate, version: int = 1) -> dict[str, Any]:
    """Return the row the defective seeder wrote for this template."""
    return {
        "id": sample_template_id(ORGANIZATION_ID, template.name),
        "organization_id": ORGANIZATION_ID,
        "name": template.name,
        "version": version,
        "schema": defective_schema(template),
        "instruction": defective_instruction(template),
        "active": False,
        "deleted_at": None,
    }


def test_defective_fields_cover_every_seeded_template() -> None:
    assert set(DEFECTIVE_FIELDS) == {template.name for template in TEMPLATES}


def test_defective_instruction_asked_for_one_object_per_finding() -> None:
    # The reason the repair exists: the envelope is not a list of findings.
    assert "one object for each security finding" in DEFECTIVE_INSTRUCTION


def test_corrected_output_differs_from_the_defective_one() -> None:
    for template in TEMPLATES:
        corrected = build_schema(template)
        defective = defective_schema(template)
        defective_fields = DEFECTIVE_FIELDS[template.name]

        assert corrected != defective
        # Every defective template redeclared `title`, and some of them also
        # `description`: both collide with the envelope.
        assert "title" in defective_fields
        assert set(defective["properties"]) == set(defective_fields)
        assert set(corrected["properties"]) == set(template.fields)
        assert not set(corrected["properties"]) & {"title", "description"}
        assert build_instruction(template) != defective_instruction(template)


def test_untouched_defective_row_is_repaired() -> None:
    for template in TEMPLATES:
        decision = decide_repair(seeded_row(template), 1, template, ORGANIZATION_ID)

        assert decision.repair is True


def test_missing_row_is_skipped() -> None:
    decision = decide_repair(None, None, TEMPLATES[0], ORGANIZATION_ID)

    assert decision.repair is False
    assert "never created" in decision.reason


def test_deleted_row_is_skipped() -> None:
    row = seeded_row(TEMPLATES[0])
    row["deleted_at"] = "2026-12-01T00:00:00+00:00"

    decision = decide_repair(row, 1, TEMPLATES[0], ORGANIZATION_ID)

    assert decision.repair is False
    assert "deleted" in decision.reason


def test_row_of_another_organization_is_skipped() -> None:
    row = seeded_row(TEMPLATES[0])
    row["organization_id"] = "0f2c8b6d-1a2b-4c3d-8e9f-0a1b2c3d4e5f"

    decision = decide_repair(row, 1, TEMPLATES[0], ORGANIZATION_ID)

    assert decision.repair is False
    assert "does not belong" in decision.reason


def test_row_of_another_name_is_skipped() -> None:
    row = seeded_row(TEMPLATES[0])
    row["name"] = TEMPLATES[1].name

    decision = decide_repair(row, 1, TEMPLATES[0], ORGANIZATION_ID)

    assert decision.repair is False
    assert "does not belong" in decision.reason


def test_newer_version_is_skipped() -> None:
    decision = decide_repair(seeded_row(TEMPLATES[0]), 2, TEMPLATES[0], ORGANIZATION_ID)

    assert decision.repair is False
    assert "newer version" in decision.reason


def test_row_without_a_version_group_is_skipped() -> None:
    decision = decide_repair(seeded_row(TEMPLATES[0]), None, TEMPLATES[0], ORGANIZATION_ID)

    assert decision.repair is False
    assert "newer version" in decision.reason


def test_edited_schema_is_skipped() -> None:
    row = seeded_row(TEMPLATES[0])
    row["schema"] = build_schema(TEMPLATES[0])

    decision = decide_repair(row, 1, TEMPLATES[0], ORGANIZATION_ID)

    assert decision.repair is False
    assert "schema no longer matches" in decision.reason


def test_edited_instruction_is_skipped() -> None:
    row = seeded_row(TEMPLATES[0])
    row["instruction"] = build_instruction(TEMPLATES[0])

    decision = decide_repair(row, 1, TEMPLATES[0], ORGANIZATION_ID)

    assert decision.repair is False
    assert "instruction no longer matches" in decision.reason


class FakeResponse:
    is_success = True
    status_code = 200
    text = ""

    def __init__(self, data: object = None) -> None:
        self.data = data

    def json(self) -> object:
        return self.data


class FakeClient:
    """Answers the reads the repair performs and records every write."""

    def __init__(self, rows: dict[str, dict[str, Any]], latest: dict[str, int]) -> None:
        self.rows = rows
        self.latest = latest
        self.calls: list[tuple[str, str, dict[str, Any]]] = []

    def __enter__(self) -> FakeClient:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append(("GET", url, kwargs))
        params = kwargs["params"]
        if url.endswith("/organizations"):
            return FakeResponse([{"id": ORGANIZATION_ID}])
        if params["select"] == "version":
            name = str(params["name"]).removeprefix("eq.")
            return FakeResponse([{"version": self.latest[name]}])
        if params.get("active") == "eq.true":
            return FakeResponse([{"id": "active-version"}])
        row = self.rows.get(str(params["id"]).removeprefix("eq."))
        return FakeResponse([row] if row is not None else [])

    def patch(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append(("PATCH", url, kwargs))
        return FakeResponse()

    def post(self, url: str, **kwargs: Any) -> FakeResponse:
        self.calls.append(("POST", url, kwargs))
        return FakeResponse()

    def writes(self) -> list[tuple[str, dict[str, Any]]]:
        return [(method, kwargs) for method, _, kwargs in self.calls if method != "GET"]


def client_for(edited: bool = False) -> FakeClient:
    """Return a client whose organization holds the rows the defective seeder wrote."""
    rows = {
        sample_template_id(ORGANIZATION_ID, template.name): seeded_row(template)
        for template in TEMPLATES
    }
    if edited:
        first = sample_template_id(ORGANIZATION_ID, TEMPLATES[0].name)
        rows[first]["schema"] = build_schema(TEMPLATES[0])
    return FakeClient(rows, {template.name: 1 for template in TEMPLATES})


def use_client(monkeypatch: pytest.MonkeyPatch, client: FakeClient) -> None:
    monkeypatch.setattr(
        repair,
        "get_config",
        lambda: SimpleNamespace(
            supabase_url="http://127.0.0.1:54321",
            supabase_service_role_key="local-service-role-key",
        ),
    )
    monkeypatch.setattr(repair.httpx, "Client", lambda **kwargs: client)


def test_dry_run_reports_what_would_be_repaired_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    client = client_for()
    use_client(monkeypatch, client)

    outcomes = repair.run(None, UUID(ORGANIZATION_ID), dry_run=True)

    assert client.writes() == []
    assert [outcome.name for outcome in outcomes if outcome.repaired] == [
        template.name for template in TEMPLATES
    ]
    printed = capsys.readouterr().out
    assert f"Would repair {TEMPLATES[0].name}: version 2 would become active" in printed


def test_dry_run_still_skips_a_row_that_no_longer_matches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = client_for(edited=True)
    use_client(monkeypatch, client)

    outcomes = repair.run(None, UUID(ORGANIZATION_ID), dry_run=True)

    assert client.writes() == []
    skipped = {outcome.name: outcome.detail for outcome in outcomes if not outcome.repaired}
    assert skipped == {TEMPLATES[0].name: "the schema no longer matches the defective output"}


def test_repair_deactivates_the_active_version_before_inserting_the_new_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = client_for()
    use_client(monkeypatch, client)

    outcomes = repair.run(None, UUID(ORGANIZATION_ID))

    writes = client.writes()
    assert [method for method, _ in writes] == ["PATCH", "POST"] * len(TEMPLATES)
    assert writes[0][1]["json"] == {"active": False}
    assert writes[1][1]["json"] == {
        "organization_id": ORGANIZATION_ID,
        "name": TEMPLATES[0].name,
        "version": 2,
        "schema": build_schema(TEMPLATES[0]),
        "instruction": build_instruction(TEMPLATES[0]),
        "active": True,
    }
    assert all(outcome.repaired for outcome in outcomes)


def test_main_passes_dry_run_and_reports_without_writing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    client = client_for()
    use_client(monkeypatch, client)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "repair_sample_templates",
            "--organization-id",
            ORGANIZATION_ID,
            "--dry-run",
        ],
    )

    assert repair.main() == 0

    assert client.writes() == []
    assert f"Would repair: {len(TEMPLATES)}" in capsys.readouterr().out
