"""Reanalysis against local Supabase (HU-10, T4).

There are no doubles here: the request enters over HTTP, the use case makes the
decision, and the database persists it. These tests verify the contract requirements:

- reanalysis opens a job with `type = 'reanalisis'` and sets the document to
  `in_progress` (CA-03, HU assumption 9),
- rejections include their error code (SP-01, SP-02, SP-03),
- when the result is registered, the previous analysis is saved in
  `analysis_history` with `replaced_by`, and the new one becomes current
  in `document_analyses` with the same `document_id` (CA-02, CA-11).
"""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Config

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration

# Default chunking (3 pages per block, 1-page overlap) produces
# these ranges for a five-page document.
TOTAL_PAGES = 5
PAGE_RANGES = [(1, 3), (3, 5)]


def _plantilla_active(client: TestClient, user: IntegrationUser) -> dict[str, Any]:
    """Return the active template visible to the user."""
    response = client.get(
        "/api/v1/templates/active",
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert response.status_code == 200, response.text
    return dict(response.json()["data"])


def _create_template_v2(
    admin: SupabaseAdmin,
    user: IntegrationUser,
    plantilla_v1: dict[str, Any],
) -> dict[str, Any]:
    """Create active template version 2, representing the updated current version."""
    return admin.insert(
        "extraction_templates",
        {
            "organization_id": user.organization_id,
            "name": "Generic v2",
            "version": 2,
            "schema": plantilla_v1["schema"],
            "instruction": plantilla_v1["instruction"],
            "active": True,
        },
    )


@pytest.fixture
def current_template_v2(admin: SupabaseAdmin):
    """Create template version 2 and delete it after the test.

    `extraction_templates.organization_id` does not support `on delete cascade`:
    an organization template prevents the test organization from being deleted,
    so it is removed here.
    """
    creadas: list[str] = []

    def _create(user: IntegrationUser, plantilla_v1: dict[str, Any]) -> dict[str, Any]:
        template = _create_template_v2(admin, user, plantilla_v1)
        creadas.append(str(template["id"]))
        return template

    yield _create

    for template_id in creadas:
        # The current analysis and history reference the template, and those
        # references do not allow `on delete cascade`: delete them first.
        #
        # Delete history first, using `replaced_by`: the history entry stores
        # the template from the **previous** analysis, so find it through the
        # current analysis that replaced it, not by `template_id`.
        analyses = admin.rows(
            "document_analyses",
            {"template_id": f"eq.{template_id}", "select": "id"},
        )
        for analysis in analyses:
            admin.delete("analysis_history", {"replaced_by": f"eq.{analysis['id']}"})
        admin.delete("analysis_history", {"template_id": f"eq.{template_id}"})
        admin.delete("document_analyses", {"template_id": f"eq.{template_id}"})
        admin.delete("extraction_templates", {"id": f"eq.{template_id}"})


def _upload_file(local_config: Config, path: str) -> None:
    """Upload the PDF to the private bucket.

    Reanalysis requires the document to be **archived**, and the bucket is the
    only place where the file is stored (ADR-20). The upload uses the service
    key because this is a test operation, not an end-user request.
    """
    response = httpx.post(
        f"{local_config.supabase_url}/storage/v1/object/documents/{path}",
        headers={
            "apikey": local_config.supabase_service_role_key,
            "Authorization": f"Bearer {local_config.supabase_service_role_key}",
            "Content-Type": "application/pdf",
        },
        content=b"%PDF-1.4\n% test document\n",
        timeout=30.0,
    )
    response.raise_for_status()


def _create_document(
    admin: SupabaseAdmin,
    user: IntegrationUser,
    local_config: Config,
    status: str = "completed",
    archivado: bool = True,
) -> str:
    """Create an already analyzed document, with or without an archived file."""
    document = admin.insert(
        "documents",
        {
            "user_id": user.id,
            "organization_id": user.organization_id,
            "file_name": "report.pdf",
            "sha256_hash": uuid.uuid4().hex * 2,
            "total_pages": TOTAL_PAGES,
            "size_bytes": 256,
            "processing_mode": "browser_local",
            "status": status,
        },
    )
    document_id = str(document["id"])
    if archivado:
        path = f"{user.organization_id}/{user.id}/{document_id}.pdf"
        _upload_file(local_config, path)
        admin.update(
            "documents",
            {"id": f"eq.{document_id}"},
            {"file_path": path, "archived_at": "2026-01-01T00:00:00Z"},
        )
    return document_id


def _create_analysis(
    admin: SupabaseAdmin,
    user: IntegrationUser,
    document_id: str,
    template_id: str,
    template_version: int,
    risks: list[dict[str, Any]] | None = None,
) -> str:
    """Create the document's current analysis."""
    analysis = admin.insert(
        "document_analyses",
        {
            "document_id": document_id,
            "user_id": user.id,
            "template_id": template_id,
            "template_version": template_version,
            "model": "test-model",
            "total_chunks": 2,
            "executive_summary": "Original analysis.",
            "risks": risks if risks is not None else [_risk("r-a")],
            "summaries": [],
        },
    )
    return str(analysis["id"])


def _risk(key: str, **data: Any) -> dict[str, Any]:
    """Return a risk that satisfies the result contract."""
    risk: dict[str, Any] = {
        "key": key,
        "title": "Unencrypted credential handling",
        "description": "Credentials appear in plain text.",
        "data": {},
        "evidence": {"paginas": [2], "cita": "The keys appear in plain text."},
        "confidence": "alta",
    }
    risk.update(data)
    return risk


def _chunks(risks: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Return the two default chunks in the browser's format."""
    risks = risks if risks is not None else [_risk("r-c")]
    return [
        {
            "chunk_index": 0,
            "start_page": 1,
            "end_page": 3,
            "texto": "The first chunk text.",
            "resumen": "The first chunk discusses access.",
            "risks": risks,
        },
        {
            "chunk_index": 1,
            "start_page": 3,
            "end_page": 5,
            "texto": "The second chunk text.",
            "resumen": "The second chunk concludes the document.",
            "risks": [],
        },
    ]


def _submit_analysis(
    client: TestClient,
    user: IntegrationUser,
    document_id: str,
    template: dict[str, Any],
    risks: list[dict[str, Any]] | None = None,
):
    """Register the analysis result (reanalysis in this case)."""
    return client.post(
        f"/api/v1/documents/{document_id}/analysis",
        json={
            "plantillaId": template["template_id"],
            "plantillaVersion": template["version"],
            "resumenEjecutivo": "Reanalysis exposes credentials in plain text.",
            "risks": risks if risks is not None else [_risk("r-c")],
            "chunks": _chunks(risks),
        },
        headers={"Authorization": f"Bearer {user.token}"},
    )


def _request_reanalysis(client: TestClient, user: IntegrationUser, document_id: str):
    """Request reanalysis of the document."""
    return client.post(
        f"/api/v1/documents/{document_id}/reanalyze",
        headers={"Authorization": f"Bearer {user.token}"},
    )


def test_reanalysis_opens_a_reanalysis_job(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config: Config,
    current_template_v2,
) -> None:
    """CA-03: reanalysis is another job, with its own type."""
    user = test_user()
    plantilla_v1 = _plantilla_active(client, user)
    plantilla_v2 = current_template_v2(user, plantilla_v1)
    document_id = _create_document(admin, user, local_config)
    _create_analysis(
        admin,
        user,
        document_id,
        plantilla_v1["template_id"],
        plantilla_v1["version"],
    )

    response = _request_reanalysis(client, user, document_id)

    assert response.status_code == 201, response.text
    data = response.json()["data"]
    assert data["document_id"] == document_id
    assert data["template_id"] == plantilla_v2["id"]
    assert data["template_version"] == 2

    job = admin.rows("jobs", {"id": f"eq.{data['trabajo_id']}", "select": "*"})[0]
    assert job["type"] == "reanalysis"
    assert job["document_id"] == document_id

    document = admin.rows("documents", {"id": f"eq.{document_id}", "select": "status"})[0]
    assert document["status"] == "in_progress"


def test_unarchived_document_cannot_be_reanalyzed(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config: Config,
    current_template_v2,
) -> None:
    """SP-01: reanalysis requires the file, and the document state remains unchanged."""
    user = test_user()
    plantilla_v1 = _plantilla_active(client, user)
    current_template_v2(user, plantilla_v1)
    document_id = _create_document(admin, user, local_config, archivado=False)
    _create_analysis(
        admin,
        user,
        document_id,
        plantilla_v1["template_id"],
        plantilla_v1["version"],
    )

    response = _request_reanalysis(client, user, document_id)

    assert response.status_code == 409, response.text
    assert response.json()["errors"][0]["codigo"] == "document_not_archived"
    assert admin.rows("jobs", {"document_id": f"eq.{document_id}"}) == []


def test_document_in_progress_cannot_be_reanalyzed(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config: Config,
    current_template_v2,
) -> None:
    """SP-03: a document that is already being analyzed cannot be reanalyzed."""
    user = test_user()
    plantilla_v1 = _plantilla_active(client, user)
    current_template_v2(user, plantilla_v1)
    document_id = _create_document(admin, user, local_config, status="in_progress")
    _create_analysis(
        admin,
        user,
        document_id,
        plantilla_v1["template_id"],
        plantilla_v1["version"],
    )

    response = _request_reanalysis(client, user, document_id)

    assert response.status_code == 409, response.text
    assert response.json()["errors"][0]["codigo"] == "document_in_progress"
    assert admin.rows("jobs", {"document_id": f"eq.{document_id}"}) == []


def test_unchanged_template_does_not_trigger_reanalysis(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config: Config,
    current_template_v2,
) -> None:
    """SP-02: if the template has not changed, there is nothing to update."""
    user = test_user()
    plantilla_v1 = _plantilla_active(client, user)
    plantilla_v2 = current_template_v2(user, plantilla_v1)
    document_id = _create_document(admin, user, local_config)
    # The original analysis used the active version; there is nothing to update.
    _create_analysis(
        admin,
        user,
        document_id,
        plantilla_v2["id"],
        plantilla_v2["version"],
    )

    response = _request_reanalysis(client, user, document_id)

    assert response.status_code == 409, response.text
    assert response.json()["errors"][0]["codigo"] == "template_unchanged"
    assert admin.rows("jobs", {"document_id": f"eq.{document_id}"}) == []


def test_another_users_document_cannot_be_reanalyzed(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config: Config,
    current_template_v2,
) -> None:
    """SP-10: the document belongs to its owner, and permission is checked here."""
    owner = test_user()
    other = test_user()
    plantilla_v1 = _plantilla_active(client, owner)
    current_template_v2(owner, plantilla_v1)
    document_id = _create_document(admin, owner, local_config)
    _create_analysis(
        admin,
        owner,
        document_id,
        plantilla_v1["template_id"],
        plantilla_v1["version"],
    )

    response = _request_reanalysis(client, other, document_id)

    assert response.status_code == 404, response.text
    assert admin.rows("jobs", {"document_id": f"eq.{document_id}"}) == []


def test_registering_result_moves_previous_analysis_to_history(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config: Config,
    current_template_v2,
) -> None:
    """CA-02 and CA-11: preserve the previous analysis and make the new one current."""
    user = test_user()
    plantilla_v1 = _plantilla_active(client, user)
    plantilla_v2 = current_template_v2(user, plantilla_v1)
    document_id = _create_document(admin, user, local_config)
    analisis_anterior = _create_analysis(
        admin,
        user,
        document_id,
        plantilla_v1["template_id"],
        plantilla_v1["version"],
        risks=[_risk("r-a"), _risk("r-d")],
    )

    response = _submit_analysis(
        client,
        user,
        document_id,
        {"template_id": plantilla_v2["id"], "version": 2},
        risks=[_risk("r-a"), _risk("r-c")],
    )

    assert response.status_code == 201, response.text

    current = admin.rows(
        "document_analyses",
        {"document_id": f"eq.{document_id}", "select": "*"},
    )
    assert len(current) == 1
    assert current[0]["document_id"] == document_id
    assert current[0]["template_version"] == 2
    assert current[0]["template_id"] == plantilla_v2["id"]

    history = admin.rows(
        "analysis_history",
        {"document_id": f"eq.{document_id}", "select": "*"},
    )
    assert len(history) == 1
    assert history[0]["template_version"] == 1
    assert history[0]["replaced_by"] == current[0]["id"]
    assert history[0]["id"] != analisis_anterior


def test_reanalysis_updates_findings_and_preserves_management_fields(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config: Config,
    current_template_v2,
) -> None:
    """HU-13: syncing extracted results does not overwrite human decisions."""
    user = test_user(role="analyst")
    plantilla_v1 = _plantilla_active(client, user)
    plantilla_v2 = current_template_v2(user, plantilla_v1)
    document_id = _create_document(admin, user, local_config)
    analisis_id = _create_analysis(
        admin,
        user,
        document_id,
        plantilla_v1["template_id"],
        plantilla_v1["version"],
        risks=[_risk("r-a"), _risk("r-d")],
    )
    riesgo_gestionado = admin.insert(
        "risks",
        {
            "document_id": document_id,
            "analysis_id": analisis_id,
            "key": "r-a",
            "title": "Previous finding",
            "data": {"service": "API anterior"},
            "status": "in_remediation",
            "assignee": "remediador@ejemplo.co",
            "notes": "Conservar esta gestion",
        },
    )
    riesgo_ausente = admin.insert(
        "risks",
        {
            "document_id": document_id,
            "analysis_id": analisis_id,
            "key": "r-d",
            "title": "Finding that will disappear",
            "data": {},
            "status": "closed",
            "notes": "Conservar cierre aunque desaparezca",
        },
    )

    new = _risk("r-a", title="Updated finding")
    response = _submit_analysis(
        client,
        user,
        document_id,
        {"template_id": plantilla_v2["id"], "version": 2},
        risks=[new],
    )

    assert response.status_code == 201, response.text
    rows = admin.rows(
        "risks",
        {"document_id": f"eq.{document_id}", "select": "*"},
    )
    por_key = {row["key"]: row for row in rows}
    updated = por_key["r-a"]
    assert updated["id"] == riesgo_gestionado["id"]
    assert updated["title"] == "Updated finding"
    assert updated["data"] == {}
    assert updated["status"] == "in_remediation"
    assert updated["assignee"] == "remediador@ejemplo.co"
    assert updated["notes"] == "Conservar esta gestion"
    desaparecido = por_key["r-d"]
    assert desaparecido["id"] == riesgo_ausente["id"]
    assert desaparecido["detected_in_analysis"] is False
    assert desaparecido["status"] == "closed"
    assert desaparecido["notes"] == "Conservar cierre aunque desaparezca"


def test_comparison_reports_all_three_groups(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config: Config,
    current_template_v2,
) -> None:
    """CA-12: compare risks individually, not only by count."""
    user = test_user()
    plantilla_v1 = _plantilla_active(client, user)
    plantilla_v2 = current_template_v2(user, plantilla_v1)
    document_id = _create_document(admin, user, local_config)
    _create_analysis(
        admin,
        user,
        document_id,
        plantilla_v1["template_id"],
        plantilla_v1["version"],
        risks=[_risk("r-a"), _risk("r-d")],
    )
    _submit_analysis(
        client,
        user,
        document_id,
        {"template_id": plantilla_v2["id"], "version": 2},
        risks=[_risk("r-a"), _risk("r-c")],
    )

    response = client.get(
        f"/api/v1/documents/{document_id}/comparison",
        headers={"Authorization": f"Bearer {user.token}"},
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert [risk["key"] for risk in data["persisten"]] == ["r-a"]
    assert [risk["key"] for risk in data["nuevos"]] == ["r-c"]
    assert [risk["key"] for risk in data["desaparecidos"]] == ["r-d"]
    assert data["templates_differ"] is True
    assert data["template_warning"]


def test_reanalysis_status_reports_whether_it_is_allowed(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config: Config,
    current_template_v2,
) -> None:
    """CA-04: the UI checks this state before offering the action."""
    user = test_user()
    plantilla_v1 = _plantilla_active(client, user)
    current_template_v2(user, plantilla_v1)
    document_id = _create_document(admin, user, local_config)
    _create_analysis(
        admin,
        user,
        document_id,
        plantilla_v1["template_id"],
        plantilla_v1["version"],
    )

    response = client.get(
        f"/api/v1/documents/{document_id}/reanalyze",
        headers={"Authorization": f"Bearer {user.token}"},
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["can_reanalyze"] is True
    assert data["motivo"] is None
    assert data["active_template_version"] == 2
    assert data["analysis_template_version"] == 1


def test_failed_reanalysis_keeps_previous_analysis_current(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config: Config,
    current_template_v2,
) -> None:
    """SP-08 and CA-06: if reanalysis fails midway, the previous analysis remains current."""
    user = test_user()
    plantilla_v1 = _plantilla_active(client, user)
    # Version 2 becomes active, enabling reanalysis.
    current_template_v2(user, plantilla_v1)
    document_id = _create_document(admin, user, local_config)
    _create_analysis(
        admin,
        user,
        document_id,
        plantilla_v1["template_id"],
        plantilla_v1["version"],
        risks=[_risk("r-a")],
    )

    response = _request_reanalysis(client, user, document_id)
    assert response.status_code == 201, response.text
    job_id = response.json()["data"]["trabajo_id"]

    # The engine stops midway: the client reports the failure.
    fallo_mensaje = "Analysis failed in the browser."
    fallo = client.post(
        f"/api/v1/jobs/{job_id}/progress",
        json={"status": "error", "progress": 40, "error_message": fallo_mensaje},
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert fallo.status_code == 200, fallo.text

    # The document is left in `error`...
    documents = admin.rows("documents", {"id": f"eq.{document_id}", "select": "status"})
    assert documents[0]["status"] == "error"

    # ...and the previous analysis remains current: nothing was overwritten.
    current = admin.rows(
        "document_analyses",
        {"document_id": f"eq.{document_id}", "select": "*"},
    )
    assert len(current) == 1
    assert current[0]["template_version"] == plantilla_v1["version"]
    assert current[0]["risks"][0]["key"] == "r-a"

    # Reanalysis can be retried: a document in `error` is not analyzed automatically.
    reintento = _request_reanalysis(client, user, document_id)
    assert reintento.status_code == 201, reintento.text
