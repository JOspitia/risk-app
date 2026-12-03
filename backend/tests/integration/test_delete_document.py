"""Deletion of a document, private file, and dependent data (HU-12)."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration


def _register(client: TestClient, user: IntegrationUser, hash_archivo: str) -> dict[str, str]:
    """Register a document and return its response data."""
    response = client.post(
        "/api/v1/documents",
        json={
            "file_name": "informe-eliminable.pdf",
            "sha256": hash_archivo,
            "total_pages": 1,
            "size_bytes": 14,
            "mime_type": "application/pdf",
            "service": "Example service",
            "service_version": "1.0",
            "evaluation_name": "Example report",
            "default_owner_name": "Test Owner",
            "default_owner_email": "owner@example.com",
        },
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert response.status_code == 201, response.text
    return dict(response.json()["data"])


def _upload_and_confirm(
    client: TestClient,
    user: IntegrationUser,
    data: dict[str, str],
    local_config,
) -> None:
    """Upload the test PDF and confirm its archival through the API."""
    file = b"%PDF-1.4\n%%EOF"
    subida = httpx.post(
        f"{local_config.supabase_url}/storage/v1/object/documents/{data['path']}",
        content=file,
        headers={
            "apikey": local_config.supabase_anon_key,
            "Authorization": f"Bearer {user.token}",
            "Content-Type": "application/pdf",
        },
        timeout=30,
    )
    assert subida.status_code in (200, 201), subida.text
    confirmation = client.post(
        f"/api/v1/documents/{data['document_id']}/file",
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert confirmation.status_code == 200, confirmation.text


def test_deletion_removes_file_and_dependents_and_preserves_tombstone_and_audit_log(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config,
) -> None:
    """Deletion removes the file and dependencies while preserving the audit record."""
    owner = test_user()
    reader = test_user(organization_id=owner.organization_id)
    otra_organization = test_user()
    data = _register(client, owner, "a" * 64)
    _upload_and_confirm(client, owner, data, local_config)
    document_id = data["document_id"]

    foreign_user = client.delete(
        f"/api/v1/documents/{document_id}",
        headers={"Authorization": f"Bearer {otra_organization.token}"},
    )
    assert foreign_user.status_code == 404, foreign_user.text

    # Enough dependent data to test each deletion, including that history
    # referencing the current analysis is deleted first.
    admin.insert(
        "chunks",
        {
            "document_id": document_id,
            "user_id": owner.id,
            "chunk_index": 0,
            "start_page": 1,
            "end_page": 1,
            "structured_data": [],
        },
    )
    analysis = admin.insert(
        "document_analyses",
        {"document_id": document_id, "user_id": owner.id},
    )
    admin.insert(
        "analysis_history",
        {
            "document_id": document_id,
            "user_id": owner.id,
            "replaced_by": analysis["id"],
        },
    )
    job = admin.insert(
        "jobs",
        {
            "document_id": document_id,
            "user_id": owner.id,
            "mode": "browser_local",
        },
    )
    admin.insert(
        "job_activities",
        {"job_id": job["id"], "report_id": "paso-1", "type": "bloque"},
    )
    admin.insert(
        "shared_documents",
        {"document_id": document_id, "user_id": reader.id, "shared_by_user_id": owner.id},
    )

    enlace = client.get(
        f"/api/v1/documents/{document_id}/download",
        headers={"Authorization": f"Bearer {owner.token}"},
    )
    assert enlace.status_code == 200, enlace.text
    signed_url = enlace.json()["data"]["signed_url"]

    deletion = client.delete(
        f"/api/v1/documents/{document_id}",
        headers={"Authorization": f"Bearer {owner.token}"},
    )

    assert deletion.status_code == 200, (
        deletion.text
        + " | audit_log: "
        + repr(
            admin.rows(
                "audit_log",
                {
                    "entity_id": f"eq.{document_id}",
                    "action": "eq.document.delete_failed",
                },
            )
        )
    )
    assert "file" in deletion.json()["message"].lower()
    row = admin.rows("documents", {"id": f"eq.{document_id}", "select": "*"})[0]
    assert row["deleted_at"] is not None
    assert row["file_path"] is None
    assert row["sha256_hash"] == "a" * 64
    for table in (
        "chunks",
        "document_analyses",
        "analysis_history",
        "jobs",
        "shared_documents",
    ):
        assert admin.rows(table, {"document_id": f"eq.{document_id}"}) == []
    assert admin.rows("job_activities", {"job_id": f"eq.{job['id']}"}) == []

    audit_log = admin.rows(
        "audit_log",
        {
            "entity": "eq.document",
            "entity_id": f"eq.{document_id}",
            "action": "eq.document.deleted",
        },
    )
    assert len(audit_log) == 1
    assert audit_log[0]["user_id"] == owner.id

    info = httpx.get(
        f"{local_config.supabase_url}/storage/v1/object/info/documents/{data['path']}",
        headers={
            "apikey": local_config.supabase_service_role_key,
            "Authorization": f"Bearer {local_config.supabase_service_role_key}",
        },
        timeout=30,
    )
    assert info.status_code == 400
    assert info.json().get("statusCode") == "404"
    url_vieja = httpx.get(signed_url, timeout=30)
    assert url_vieja.status_code == 400
    assert url_vieja.json().get("statusCode") == "404"

    segundo_borrado = client.delete(
        f"/api/v1/documents/{document_id}",
        headers={"Authorization": f"Bearer {owner.token}"},
    )
    assert segundo_borrado.status_code == 404, segundo_borrado.text
    listado = client.get(
        "/api/v1/documents",
        params={"scope": "my_documents"},
        headers={"Authorization": f"Bearer {owner.token}"},
    )
    assert listado.status_code == 200, listado.text
    assert document_id not in {
        document["document_id"] for document in listado.json()["data"]["documents"]
    }

    # The partial index releases the hash when the tombstone is set.
    nueva_carga = _register(client, owner, "a" * 64)
    assert nueva_carga["document_id"] != document_id


def test_shared_user_cannot_delete_but_administrator_can(
    client: TestClient,
    test_user,
    local_config,
    admin: SupabaseAdmin,
) -> None:
    """A shared user cannot delete the document, but an administrator can."""
    owner = test_user()
    analyst = test_user(organization_id=owner.organization_id)
    administrator = test_user(
        role="admin",
        organization_id=owner.organization_id,
    )
    data = _register(client, owner, "b" * 64)
    _upload_and_confirm(client, owner, data, local_config)
    admin.insert(
        "shared_documents",
        {
            "document_id": data["document_id"],
            "user_id": analyst.id,
            "shared_by_user_id": owner.id,
        },
    )

    rejection = client.delete(
        f"/api/v1/documents/{data['document_id']}",
        headers={"Authorization": f"Bearer {analyst.token}"},
    )
    assert rejection.status_code == 403, rejection.text
    row = admin.rows(
        "documents",
        {"id": f"eq.{data['document_id']}", "select": "deleted_at,file_path"},
    )[0]
    assert row["deleted_at"] is None
    assert row["file_path"] == data["path"]

    borrado_admin = client.delete(
        f"/api/v1/documents/{data['document_id']}",
        headers={"Authorization": f"Bearer {administrator.token}"},
    )
    assert borrado_admin.status_code == 200, borrado_admin.text
