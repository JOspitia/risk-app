"""Upload retry (HU-06, CA-10).

The object always uses the same path (`{document_id}.pdf`). If the upload
succeeds but confirmation does not arrive, or the upload is interrupted, the
object remains in Storage and a retry must be able to overwrite it. This is
allowed only while the document is not archived: archived files are immutable.
"""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration

FILE_CONTENT = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF"


def _register(
    client: TestClient,
    user: IntegrationUser,
    **changes: object,
) -> httpx.Response:
    """Register a document using the given hash and metadata."""
    body: dict[str, object] = {
        "file_name": "report.pdf",
        "sha256": "a" * 64,
        "total_pages": 1,
        "size_bytes": len(FILE_CONTENT),
        "mime_type": "application/pdf",
        "service": "Example service",
        "service_version": "1.0",
        "evaluation_name": "Example report",
        "default_owner_name": "Test Owner",
        "default_owner_email": "owner@example.com",
    }
    body.update(changes)
    return client.post(
        "/api/v1/documents",
        json=body,
        headers={"Authorization": f"Bearer {user.token}"},
    )


def _upload(
    local_config,
    user: IntegrationUser,
    path: str,
    content: bytes,
    *,
    overwrite: bool = False,
) -> httpx.Response:
    """Upload the file and optionally request an explicit overwrite."""
    headers = {
        "apikey": local_config.supabase_anon_key,
        "Authorization": f"Bearer {user.token}",
        "Content-Type": "application/pdf",
    }
    if overwrite:
        headers["x-upsert"] = "true"
    return httpx.post(
        f"{local_config.supabase_url}/storage/v1/object/documents/{path}",
        content=content,
        headers=headers,
        timeout=30,
    )


def _read(
    local_config,
    user: IntegrationUser,
    path: str,
) -> httpx.Response:
    """Read the object directly using the user's credentials."""
    return httpx.get(
        f"{local_config.supabase_url}/storage/v1/object/documents/{path}",
        headers={
            "apikey": local_config.supabase_anon_key,
            "Authorization": f"Bearer {user.token}",
        },
        timeout=30,
    )


def test_retry_rewrites_the_object_without_duplicating_the_document(
    client: TestClient,
    test_user,
    local_config,
) -> None:
    """CA-10: retry repeats the upload without creating another document."""
    user = test_user()

    registration = _register(client, user, sha256="c" * 64)
    assert registration.status_code == 201, registration.text
    data = registration.json()["data"]
    document_id = data["document_id"]
    path = f"{user.organization_id}/{user.id}/{document_id}.pdf"

    # Upload succeeds, but confirmation has not arrived yet.
    first = _upload(local_config, user, path, FILE_CONTENT)
    assert first.status_code in (200, 201), first.text

    # Retry: the object already exists and must be writable again.
    second = _upload(local_config, user, path, FILE_CONTENT, overwrite=True)
    assert second.status_code in (200, 201), second.text

    # Confirmation now finds the object.
    confirmation = client.post(
        f"/api/v1/documents/{document_id}/file",
        json={},
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert confirmation.status_code == 200, confirmation.text

    # The document was not duplicated: the same hash again returns 409.
    duplicate = _register(client, user, sha256="c" * 64)
    assert duplicate.status_code == 409, duplicate.text
    assert duplicate.json()["data"]["existing_document_id"] == document_id


def test_download_is_recorded_in_the_audit_log(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config,
) -> None:
    """Registration, archival, and download are recorded in the audit log."""
    user = test_user()

    registration = _register(client, user, sha256="e" * 64)
    assert registration.status_code == 201, registration.text
    document_id = registration.json()["data"]["document_id"]
    path = f"{user.organization_id}/{user.id}/{document_id}.pdf"

    upload = _upload(local_config, user, path, FILE_CONTENT)
    assert upload.status_code in (200, 201), upload.text

    confirmation = client.post(
        f"/api/v1/documents/{document_id}/file",
        json={},
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert confirmation.status_code == 200, confirmation.text

    download = client.get(
        f"/api/v1/documents/{document_id}/download",
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert download.status_code == 200, download.text

    events = admin.rows(
        "audit_log",
        {"user_id": f"eq.{user.id}", "select": "action,entity,entity_id"},
    )
    actions = [event["action"] for event in events]
    assert "document.registered" in actions
    assert "document.archived" in actions
    assert "document.downloaded" in actions
    downloaded = [event for event in events if event["action"] == "document.downloaded"]
    assert downloaded[0]["entity_id"] == document_id


def test_unarchived_object_cannot_be_read_without_active_organization(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config,
) -> None:
    """Reading one's own object requires active organization membership.

    Confirmation must read the object's metadata and requires only
    `documents.analyze`. That read must not remain available to someone who no
    longer belongs to the organization.
    """
    user = test_user()

    registration = _register(client, user, sha256="f" * 64)
    assert registration.status_code == 201, registration.text
    document_id = registration.json()["data"]["document_id"]
    path = f"{user.organization_id}/{user.id}/{document_id}.pdf"

    upload = _upload(local_config, user, path, FILE_CONTENT)
    assert upload.status_code in (200, 201), upload.text

    # With membership, the user's own object can be read.
    read = _read(local_config, user, path)
    assert read.status_code == 200, read.text

    memberships = admin.rows(
        "organization_members",
        {"user_id": f"eq.{user.id}", "select": "*"},
    )
    assert memberships, "the test user must have a membership"
    try:
        for membership in memberships:
            admin.delete(
                "organization_members",
                {
                    "organization_id": f"eq.{membership['organization_id']}",
                    "user_id": f"eq.{user.id}",
                },
            )
        # Without an active organization, the read branch is denied.
        read_without_organization = _read(local_config, user, path)
        assert read_without_organization.status_code not in (200, 204), (
            read_without_organization.text
        )
    finally:
        for membership in memberships:
            admin.insert(
                "organization_members",
                {
                    "organization_id": membership["organization_id"],
                    "user_id": membership["user_id"],
                    "role": membership["role"],
                },
            )


def test_archived_document_cannot_be_overwritten(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config,
) -> None:
    """Archived files are immutable: attempting to overwrite one is an error."""
    user = test_user()

    registration = _register(client, user, sha256="d" * 64)
    assert registration.status_code == 201, registration.text
    document_id = registration.json()["data"]["document_id"]
    path = f"{user.organization_id}/{user.id}/{document_id}.pdf"

    upload = _upload(local_config, user, path, FILE_CONTENT)
    assert upload.status_code in (200, 201), upload.text

    confirmation = client.post(
        f"/api/v1/documents/{document_id}/file",
        json={},
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert confirmation.status_code == 200, confirmation.text
    row = admin.rows("documents", {"id": f"eq.{document_id}", "select": "*"})[0]
    assert row["file_path"] == path

    # Once the document is archived, the rewrite policy no longer applies:
    # `file_path IS NULL` is its condition.
    rewrite = _upload(local_config, user, path, FILE_CONTENT, overwrite=True)
    assert rewrite.status_code not in (200, 201), rewrite.text
