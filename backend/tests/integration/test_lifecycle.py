"""A complete lifecycle test: create → read → update → delete (Gate 8).

The whole cycle of a real entity runs against the local stack, through the
public HTTP interface: the document is created, read, updated, archived, and
deleted, and each step is verified with the response the API returns.
"""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser

pytestmark = pytest.mark.integration

FILE = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF"


def _headers(user: IntegrationUser) -> dict[str, str]:
    """The authentication header of a test user."""
    return {"Authorization": f"Bearer {user.token}"}


def _register(
    client: TestClient,
    user: IntegrationUser,
    **changes: object,
) -> dict[str, str]:
    """Register a document and return its response data."""
    body: dict[str, object] = {
        "file_name": "lifecycle-report.pdf",
        "sha256": "1a" * 32,
        "total_pages": 1,
        "size_bytes": len(FILE),
        "mime_type": "application/pdf",
        "service": "Example service",
        "service_version": "1.0",
        "evaluation_name": "Lifecycle report",
        "default_owner_name": "Test Owner",
        "default_owner_email": "owner@example.com",
    }
    body.update(changes)
    response = client.post("/api/v1/documents", json=body, headers=_headers(user))
    assert response.status_code == 201, response.text
    return dict(response.json()["data"])


def test_document_lifecycle_create_read_update_delete(
    client: TestClient,
    test_user,
    local_config,
) -> None:
    """Create → read → update → delete, verified through the API."""
    user = test_user()

    # CREATE
    created = _register(client, user)
    document_id = created["document_id"]
    path = created["path"]

    # READ
    detail = client.get(f"/api/v1/documents/{document_id}", headers=_headers(user))
    assert detail.status_code == 200, detail.text
    data = detail.json()["data"]
    assert data["document_id"] == document_id
    assert data["file_name"] == "lifecycle-report.pdf"
    assert data["total_pages"] == 1
    assert data["status"] == "in_progress"
    assert data["has_file"] is False

    listing = client.get(
        "/api/v1/documents",
        params={"scope": "my_documents"},
        headers=_headers(user),
    )
    assert listing.status_code == 200, listing.text
    assert document_id in {
        document["document_id"] for document in listing.json()["data"]["documents"]
    }

    # UPDATE: the metadata of the document that has no archived file yet.
    update = client.post(
        f"/api/v1/documents/{document_id}/verify-retry",
        json={
            "file_name": "lifecycle-report-v2.pdf",
            "sha256": "2b" * 32,
            "total_pages": 3,
            "size_bytes": len(FILE),
            "mime_type": "application/pdf",
        },
        headers=_headers(user),
    )
    assert update.status_code == 200, update.text
    assert update.json()["data"]["updated"] is True

    detail = client.get(f"/api/v1/documents/{document_id}", headers=_headers(user))
    assert detail.status_code == 200, detail.text
    data = detail.json()["data"]
    assert data["file_name"] == "lifecycle-report-v2.pdf"
    assert data["total_pages"] == 3

    # The file is archived in the private bucket and confirmed through the API.
    upload = httpx.post(
        f"{local_config.supabase_url}/storage/v1/object/documents/{path}",
        content=FILE,
        headers={
            "apikey": local_config.supabase_anon_key,
            "Authorization": f"Bearer {user.token}",
            "Content-Type": "application/pdf",
        },
        timeout=30,
    )
    assert upload.status_code in (200, 201), upload.text

    confirmation = client.post(
        f"/api/v1/documents/{document_id}/file",
        headers=_headers(user),
    )
    assert confirmation.status_code == 200, confirmation.text

    detail = client.get(f"/api/v1/documents/{document_id}", headers=_headers(user))
    assert detail.status_code == 200, detail.text
    assert detail.json()["data"]["has_file"] is True

    # DELETE
    deletion = client.delete(f"/api/v1/documents/{document_id}", headers=_headers(user))
    assert deletion.status_code == 200, deletion.text

    # The document is gone from the API.
    assert client.get(f"/api/v1/documents/{document_id}", headers=_headers(user)).status_code == 404
    listing = client.get(
        "/api/v1/documents",
        params={"scope": "my_documents"},
        headers=_headers(user),
    )
    assert listing.status_code == 200, listing.text
    assert document_id not in {
        document["document_id"] for document in listing.json()["data"]["documents"]
    }

    # The private file is gone from the bucket.
    info = httpx.get(
        f"{local_config.supabase_url}/storage/v1/object/info/documents/{path}",
        headers={
            "apikey": local_config.supabase_service_role_key,
            "Authorization": f"Bearer {local_config.supabase_service_role_key}",
        },
        timeout=30,
    )
    assert info.status_code == 400, info.text
    assert info.json().get("statusCode") == "404"

    # The tombstone keeps the history: the same file can be registered again.
    recreated = _register(client, user, sha256="1a" * 32)
    assert recreated["document_id"] != document_id
