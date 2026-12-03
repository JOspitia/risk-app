"""Analysis result against local Supabase (HU-07, T1).

There are no doubles here: the request enters over HTTP, the use case validates it,
and the database persists it. These tests verify the contract requirements:

- a valid result is persisted **in full** (completed document, blocks with their
  ranges, and analysis with its executive summary),
- an invalid result is rejected with **422** and **nothing is persisted**
  (CA-04, CA-05, CA-08, CA-13, and SP-06 through SP-13),
- if a job exists, it is closed with the analysis (ADR-29, ADR-47).
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration

# Default chunking (3 pages per block, 1-page overlap) produces
# these ranges for a five-page document.
TOTAL_PAGINAS = 5
RANGOS = [(1, 3), (3, 5)]


def _register(client: TestClient, user: IntegrationUser, **changes: object) -> str:
    """Register and archive the test PDF, then return its document identifier."""
    pdf_bytes = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF"
    body: dict[str, object] = {
            "file_name": "report.pdf",
        "sha256": "a" * 64,
        "total_pages": TOTAL_PAGINAS,
        "size_bytes": len(pdf_bytes),
        "mime_type": "application/pdf",
        "service": "Example service",
        "service_version": "1.0",
        "evaluation_name": "Example report",
        "default_owner_name": "Test Owner",
        "default_owner_email": "owner@example.com",
    }
    body.update(changes)
    response = client.post(
        "/api/v1/documents",
        json=body,
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert response.status_code == 201, response.text
    data = response.json()["data"]
    document_id = str(data["document_id"])
    config = client.app.state.config
    upload = httpx.post(
        f"{config.supabase_url}/storage/v1/object/documents/{data['path']}",
        content=pdf_bytes,
        headers={
            "apikey": config.supabase_anon_key,
            "Authorization": f"Bearer {user.token}",
            "Content-Type": "application/pdf",
        },
        timeout=30,
    )
    assert upload.status_code in (200, 201), upload.text
    confirmation = client.post(
        f"/api/v1/documents/{document_id}/file",
        json={},
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert confirmation.status_code == 200, confirmation.text
    return document_id


def _template(client: TestClient, user: IntegrationUser) -> dict[str, Any]:
    """Return the active template visible to the user."""
    response = client.get(
        "/api/v1/templates/active",
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert response.status_code == 200, response.text
    data = dict(response.json()["data"])
    assert set(data) == {"template_id", "version", "instruction", "schema"}
    return data


def _risk(key: str = "r-1", pages: list[int] | None = None, **changes: Any) -> dict[str, Any]:
    """Return a risk that satisfies the result contract."""
    risk: dict[str, Any] = {
        "key": key,
        "title": "Unencrypted credential handling",
        "description": "Credentials appear in plain text in section 4.2.",
        "data": {},
        "evidence": {"pages": pages or [2], "quote": "The keys appear in plain text."},
        "confidence": "alta",
    }
    risk.update(changes)
    return risk


def _chunks_de_la_peticion() -> list[dict[str, Any]]:
    """Return chunks using the public English HTTP contract."""
    return [
        {
            "chunk_index": 0,
            "start_page": 1,
            "end_page": 3,
            "summary": "The first chunk discusses access.",
            "risks": [_risk("r-1", [2])],
        },
        {
            "chunk_index": 1,
            "start_page": 3,
            "end_page": 5,
            "summary": "The second chunk concludes the document.",
            "risks": [],
        },
    ]


def _analysis(template: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """Return a result using the public English HTTP contract."""
    body: dict[str, Any] = {
        "template_id": template["template_id"],
        "template_version": template["version"],
        "total_chunks": 2,
        "executive_summary": "The document exposes credentials in plain text.",
        "risks": [_risk()],
        "chunks": _chunks_de_la_peticion(),
    }
    body.update(changes)
    return body


def _analisis_de_la_peticion(template: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """Return the same result under the request-specific helper name."""
    return _analysis(template, **changes)


def _submit(
    client: TestClient,
    user: IntegrationUser,
    document_id: str,
    body: dict[str, Any],
):
    return client.post(
        f"/api/v1/documents/{document_id}/analysis",
        json=body,
        headers={"Authorization": f"Bearer {user.token}"},
    )


def _nothing_persisted(admin: SupabaseAdmin, document_id: str) -> None:
    """Assert that no analysis or chunks were saved and the document is not completed."""
    assert admin.rows("document_analyses", {"document_id": f"eq.{document_id}"}) == []
    assert admin.rows("chunks", {"document_id": f"eq.{document_id}"}) == []
    document = admin.rows("documents", {"id": f"eq.{document_id}", "select": "status"})[0]
    assert document["status"] == "in_progress"


def test_active_template_is_queried(
    client: TestClient,
    test_user,
) -> None:
    """HU-07 7.3: the browser requests the template before analysis."""
    user = test_user()

    response = client.get(
        "/api/v1/templates/active",
        headers={"Authorization": f"Bearer {user.token}"},
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["version"] >= 1
    assert data["instruction"]
    assert data["schema"]["type"] == "object"


def test_valid_analysis_is_fully_persisted(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """CA-08: the document, chunks, and analysis are written together."""
    user = test_user()
    template = _template(client, user)
    document_id = _register(client, user)

    response = _submit(client, user, document_id, _analysis(template))

    assert response.status_code == 201, response.text
    data = response.json()["data"]
    assert data["document_id"] == document_id
    assert data["executive_summary"].startswith("The document exposes")
    assert data["total_chunks"] == 2

    document = admin.rows("documents", {"id": f"eq.{document_id}", "select": "status"})[0]
    assert document["status"] == "completed"

    chunks = admin.rows(
        "chunks",
        {"document_id": f"eq.{document_id}", "select": "chunk_index,start_page,end_page,summary"},
    )
    assert len(chunks) == 2
    assert [(b["chunk_index"], b["start_page"], b["end_page"]) for b in chunks] == [
        (0, 1, 3),
        (1, 3, 5),
    ]

    analysis = admin.rows(
        "document_analyses",
        {"document_id": f"eq.{document_id}", "select": "*"},
    )[0]
    assert analysis["executive_summary"].startswith("The document exposes")
    assert analysis["total_chunks"] == 2
    assert analysis["template_id"] == template["template_id"]
    assert analysis["template_version"] == template["version"]
    assert len(analysis["risks"]) == 1
    assert analysis["risks"][0]["key"] == "r-1"


def test_another_visible_active_organization_template_can_be_used(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """Another active template can be selected without changing it for the organization."""
    user = test_user()
    active = _template(client, user)
    template_id = str(uuid4())
    admin.insert(
        "extraction_templates",
        {
            "id": template_id,
            "organization_id": user.organization_id,
            "name": f"Test template {template_id[:8]}",
            "version": 1,
            "instruction": active["instruction"],
            "schema": active["schema"],
            "active": True,
        },
    )
    document_id = _register(client, user)
    elegida = {**active, "template_id": template_id}

    try:
        response = _submit(client, user, document_id, _analysis(elegida))

        assert response.status_code == 201, response.text
        saved = admin.rows(
            "document_analyses",
            {
                "document_id": f"eq.{document_id}",
                "select": "template_id,template_version",
            },
        )
        assert saved == [{"template_id": template_id, "template_version": 1}]
    finally:
        admin.delete("documents", {"id": f"eq.{document_id}"})
        admin.delete("extraction_templates", {"id": f"eq.{template_id}"})


def test_result_is_also_persisted_using_the_request_shape(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """The persisted SQL chunk summary uses the English `summary` column."""
    user = test_user()
    template = _template(client, user)
    document_id = _register(client, user)

    response = _submit(client, user, document_id, _analisis_de_la_peticion(template))

    assert response.status_code == 201, response.text
    chunks = admin.rows(
        "chunks",
        {
            "document_id": f"eq.{document_id}",
            "select": "chunk_index,start_page,end_page,summary",
        },
    )
    assert [(b["chunk_index"], b["start_page"], b["end_page"]) for b in chunks] == [
        (0, 1, 3),
        (1, 3, 5),
    ]
    assert [chunk["summary"] for chunk in chunks] == [
        "The first chunk discusses access.",
        "The second chunk concludes the document.",
    ]


def test_analysis_completes_the_job_when_present(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """ADR-29 and ADR-47: step 6 also closes the job."""
    user = test_user()
    template = _template(client, user)
    document_id = _register(client, user)
    job = admin.insert(
        "jobs",
        {
            "document_id": document_id,
            "user_id": user.id,
            "type": "analysis",
            "status": "in_progress",
            "progress": 50,
            "current_step": "reduciendo",
            "mode": "browser_local",
            "started_at": "2026-01-01T00:00:00Z",
        },
    )

    response = _submit(client, user, document_id, _analysis(template))

    assert response.status_code == 201, response.text
    row = admin.rows("jobs", {"id": f"eq.{job['id']}", "select": "*"})[0]
    assert row["status"] == "completed"
    assert row["progress"] == 100
    assert row["finished_at"] is not None
    assert row["duration_ms"] is not None


@pytest.mark.parametrize(
    ("name", "changes", "error_code"),
    [
        (
            "duplicate_key",
            {"risks": [_risk("r-1"), _risk("r-1")]},
            "invalid_analysis_risk",
        ),
        (
            "evidence_out_of_range",
            {"risks": [_risk("r-1", [9])]},
            "invalid_analysis_risk",
        ),
        ("too_few_chunks", {"chunks": _chunks_de_la_peticion()[:1]}, "invalid_analysis_chunks"),
        (
            "inconsistent_ranges",
            {"chunks": [{**_chunks_de_la_peticion()[0], "start_page": 2}]},
            "invalid_analysis_chunks",
        ),
        (
            "invalid_confidence",
            {"risks": [_risk(confidence="altisima")]},
            "invalid_analysis_risk",
        ),
        (
            "template_schema_violation",
            {"risks": [_risk(data={"campo_inventado": "x"})]},
            "invalid_analysis_schema",
        ),
        (
            "inactive_template",
            {"template_id": "00000000-0000-4000-8000-000000000009"},
            "template_inactive",
        ),
        (
            "different_version",
            {"template_version": 99},
            "template_inactive",
        ),
    ],
    ids=[
        "duplicate_key",
        "evidence_out_of_range",
        "too_few_chunks",
        "inconsistent_ranges",
        "invalid_confidence",
        "template_schema_violation",
        "inactive_template",
        "different_version",
    ],
)
def test_invalid_analysis_persists_nothing(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    name: str,
    changes: dict[str, Any],
    error_code: str,
) -> None:
    """CA-04, CA-05, and CA-13: 422 with no rows persisted."""
    user = test_user()
    template = _template(client, user)
    document_id = _register(client, user)

    response = _submit(client, user, document_id, _analysis(template, **changes))

    assert response.status_code == 422, f"{name}: {response.text}"
    assert response.json()["success"] is False
    # Each failure has its own code, confirming rejection for the intended
    # reason rather than for a different rule.
    assert response.json()["errors"][0]["codigo"] == error_code, name
    _nothing_persisted(admin, document_id)


def test_another_users_document_is_not_analyzed(
    client: TestClient,
    test_user,
) -> None:
    """CA-05: only the document owner can analyze it."""
    owner = test_user()
    other = test_user()
    template = _template(client, owner)
    document_id = _register(client, owner)

    response = _submit(client, other, document_id, _analysis(template))

    assert response.status_code == 404, response.text


def test_analysis_requires_permission(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """CA-09: analysis is denied without `documents.analyze`."""
    owner = test_user()
    reader = test_user(role="auditor", organization_id=owner.organization_id)
    template = _template(client, owner)
    document_id = _register(client, owner)

    response = _submit(client, reader, document_id, _analysis(template))

    assert response.status_code == 403, response.text
    _nothing_persisted(admin, document_id)
