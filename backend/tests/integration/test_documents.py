"""HTTP flow for private document upload and archival (HU-06)."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration


def _register(client: TestClient, user: IntegrationUser, **changes: object):
    """Register a document with the test's default metadata."""
    body: dict[str, object] = {
        "file_name": "report.pdf",
        "sha256": "a" * 64,
        "total_pages": 1,
        "size_bytes": 256,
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


def test_document_is_archived_and_downloaded_as_attachment(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config,
) -> None:
    """CA-01, CA-07, CA-08, CA-10, CA-11, and CA-12."""
    user = test_user()
    file = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF"

    registro = _register(client, user, size_bytes=len(file))

    assert registro.status_code == 201
    data = registro.json()["data"]
    document_id = data["document_id"]
    path = f"{user.organization_id}/{user.id}/{document_id}.pdf"
    assert data["path"] == path
    subida = httpx.post(
        f"{local_config.supabase_url}/storage/v1/object/documents/{path}",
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
        f"/api/v1/documents/{document_id}/file",
        json={},
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert confirmation.status_code == 200, confirmation.text
    row = admin.rows("documents", {"id": f"eq.{document_id}", "select": "*"})[0]
    assert row["file_path"] == path
    assert row["size_bytes"] == len(file)
    assert row["mime_type"] == "application/pdf"
    assert row["archived_at"] is not None

    descarga = client.get(
        f"/api/v1/documents/{document_id}/download",
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert descarga.status_code == 200
    data_descarga = descarga.json()["data"]
    assert data_descarga["expires_in"] == 3600
    respuesta_archivo = httpx.get(data_descarga["signed_url"], timeout=30)
    assert respuesta_archivo.status_code == 200
    assert respuesta_archivo.headers["content-type"].startswith("application/pdf")
    assert respuesta_archivo.headers["content-disposition"].startswith("attachment")
    assert respuesta_archivo.content == file


def test_duplicate_file_returns_reference_without_creating_another_document(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """CA-05: the partial index handles races between concurrent registrations."""
    user = test_user()
    hash_archivo = "b" * 64

    first = _register(client, user, sha256=hash_archivo)
    second = _register(client, user, sha256=hash_archivo)

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["data"]["documento_existente_id"] == first.json()["data"]["document_id"]
    rows = admin.rows(
        "documents",
        {"user_id": f"eq.{user.id}", "sha256_hash": f"eq.{hash_archivo}"},
    )
    assert len(rows) == 1


def test_file_over_limit_is_rejected_before_registration(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """CA-03: the 413 rejection occurs before rows are created or URLs are signed."""
    user = test_user()
    hash_archivo = "c" * 64

    response = _register(
        client,
        user,
        sha256=hash_archivo,
        size_bytes=50 * 1024 * 1024 + 1,
    )

    assert response.status_code == 413
    assert "50 MB" in response.json()["message"]
    assert (
        admin.rows(
            "documents",
            {"user_id": f"eq.{user.id}", "sha256_hash": f"eq.{hash_archivo}"},
        )
        == []
    )


def test_user_without_permission_cannot_register_documents(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """A user without permission cannot register documents or create rows."""
    user = test_user(role="auditor")
    hash_archivo = "d" * 64

    response = _register(client, user, sha256=hash_archivo)

    assert response.status_code == 403
    assert (
        admin.rows(
            "documents",
            {"user_id": f"eq.{user.id}", "sha256_hash": f"eq.{hash_archivo}"},
        )
        == []
    )


def test_direct_storage_rejects_user_without_analysis_permission(
    test_user,
    admin: SupabaseAdmin,
    local_config,
) -> None:
    """Storage denies direct uploads when analysis permission is missing."""
    user = test_user(role="auditor")
    document_id = "f8a17960-121f-4f5f-9234-4f102b02ae55"
    admin.insert(
        "documents",
        {
            "id": document_id,
            "user_id": user.id,
            "organization_id": user.organization_id,
            "file_name": "report.pdf",
            "sha256_hash": "f" * 64,
            "total_pages": 1,
            "size_bytes": 12,
            "mime_type": "application/pdf",
            "processing_mode": "browser_local",
        },
    )

    response = httpx.post(
        f"{local_config.supabase_url}/storage/v1/object/documents/"
        f"{user.organization_id}/{user.id}/{document_id}.pdf",
        content=b"%PDF-1.4\n%%EOF",
        headers={
            "apikey": local_config.supabase_anon_key,
            "Authorization": f"Bearer {user.token}",
            "Content-Type": "application/pdf",
        },
        timeout=30,
    )

    assert response.status_code in (400, 403), response.text


def test_user_from_another_organization_cannot_download_document(
    client: TestClient,
    test_user,
) -> None:
    """A user from another organization cannot obtain a download URL."""
    owner = test_user()
    otro_user = test_user()
    registro = _register(client, owner, sha256="e" * 64)
    document_id = registro.json()["data"]["document_id"]

    descarga = client.get(
        f"/api/v1/documents/{document_id}/download",
        headers={"Authorization": f"Bearer {otro_user.token}"},
    )

    assert descarga.status_code == 404


def test_direct_storage_requires_file_download_permission(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config,
) -> None:
    """Direct reads and API downloads require download permission."""
    owner = test_user()
    reader = test_user(
        role="auditor",
        organization_id=owner.organization_id,
    )
    file = b"%PDF-1.4\n%%EOF"
    registro = _register(client, owner, size_bytes=len(file))
    data = registro.json()["data"]
    subida = httpx.post(
        f"{local_config.supabase_url}/storage/v1/object/documents/{data['path']}",
        content=file,
        headers={
            "apikey": local_config.supabase_anon_key,
            "Authorization": f"Bearer {owner.token}",
            "Content-Type": "application/pdf",
        },
        timeout=30,
    )
    assert subida.status_code in (200, 201), subida.text
    document_id = data["document_id"]
    confirmation = client.post(
        f"/api/v1/documents/{document_id}/file",
        headers={"Authorization": f"Bearer {owner.token}"},
    )
    assert confirmation.status_code == 200, confirmation.text

    admin.delete(
        "role_permissions",
        {"role": "eq.auditor", "permission": "eq.files.download"},
    )
    try:
        descarga_api = client.get(
            f"/api/v1/documents/{document_id}/download",
            headers={"Authorization": f"Bearer {reader.token}"},
        )
        assert descarga_api.status_code == 403, descarga_api.text
        lectura_directa = httpx.get(
            f"{local_config.supabase_url}/storage/v1/object/documents/{data['path']}",
            headers={
                "apikey": local_config.supabase_anon_key,
                "Authorization": f"Bearer {reader.token}",
            },
            timeout=30,
        )
        # Storage responds with 400 and puts the actual status (404) in the body:
        # the object is not visible to the reader.
        assert lectura_directa.status_code == 400, lectura_directa.text
        assert lectura_directa.json().get("statusCode") == "404"
    finally:
        admin.insert(
            "role_permissions",
            {"role": "auditor", "permission": "files.download"},
        )


def test_api_does_not_return_download_without_file_download_permission(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """CA-09: `documents.analyze` without `files.download` returns 403.

    The permission is checked before looking up the row (ADR-30), so the 403
    does not depend on whether the document exists: no signed URL is issued and
    no download takes place.
    """
    user = test_user()
    registro = _register(client, user, sha256="3" * 64)
    assert registro.status_code == 201, registro.text
    document_id = registro.json()["data"]["document_id"]

    admin.delete(
        "role_permissions",
        {"role": "eq.analyst", "permission": "eq.files.download"},
    )
    try:
        descarga = client.get(
            f"/api/v1/documents/{document_id}/download",
            headers={"Authorization": f"Bearer {user.token}"},
        )
        assert descarga.status_code == 403, descarga.text
        assert descarga.json()["errors"][0]["codigo"] == "forbidden"
    finally:
        admin.insert(
            "role_permissions",
            {"role": "analyst", "permission": "files.download"},
        )


def test_failed_upload_keeps_document_and_retry_does_not_duplicate_it(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config,
) -> None:
    """CA-10: without an object there is no archive, and retrying creates no duplicate."""
    user = test_user()
    file = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF"
    hash_archivo = "4" * 64

    registro = _register(client, user, sha256=hash_archivo, size_bytes=len(file))
    assert registro.status_code == 201, registro.text
    data = registro.json()["data"]
    document_id = data["document_id"]
    path = data["path"]

    # The object is not in Storage yet: confirmation returns 404 and the row
    # still has no file, but the document remains registered.
    confirmation = client.post(
        f"/api/v1/documents/{document_id}/file",
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert confirmation.status_code == 404, confirmation.text
    row = admin.rows("documents", {"id": f"eq.{document_id}", "select": "*"})[0]
    assert row["file_path"] is None

    # Upload and confirm the object: the document is archived.
    subida = httpx.post(
        f"{local_config.supabase_url}/storage/v1/object/documents/{path}",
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
        f"/api/v1/documents/{document_id}/file",
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert confirmation.status_code == 200, confirmation.text
    row = admin.rows("documents", {"id": f"eq.{document_id}", "select": "*"})[0]
    assert row["file_path"] == path

    # Retrying does not create a duplicate: the same hash returns 409 with a reference.
    second = _register(client, user, sha256=hash_archivo, size_bytes=len(file))
    assert second.status_code == 409, second.text
    assert second.json()["data"]["documento_existente_id"] == document_id
    rows = admin.rows(
        "documents",
        {"user_id": f"eq.{user.id}", "sha256_hash": f"eq.{hash_archivo}"},
    )
    assert len(rows) == 1


def test_hostile_filename_is_sanitized_and_object_uses_document_id(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config,
) -> None:
    """CE-01 and CA-11: the client filename is metadata, not the object name."""
    user = test_user()
    file = b"%PDF-1.4\n%%EOF"

    registro = _register(
        client,
        user,
        file_name="../../etc/passwd.pdf",
        sha256="5" * 64,
        size_bytes=len(file),
    )
    assert registro.status_code == 201, registro.text
    data = registro.json()["data"]
    document_id = data["document_id"]
    path = f"{user.organization_id}/{user.id}/{document_id}.pdf"
    assert data["path"] == path

    row = admin.rows("documents", {"id": f"eq.{document_id}", "select": "*"})[0]
    name = row["file_name"]
    assert "/" not in name
    assert "\\" not in name
    assert ".." not in name
    assert name == "etcpasswd.pdf"

    subida = httpx.post(
        f"{local_config.supabase_url}/storage/v1/object/documents/{path}",
        content=file,
        headers={
            "apikey": local_config.supabase_anon_key,
            "Authorization": f"Bearer {user.token}",
            "Content-Type": "application/pdf",
        },
        timeout=30,
    )
    assert subida.status_code in (200, 201), subida.text

    # The object stored in the bucket is named after the document, not the
    # filename sent by the client.
    objeto = httpx.get(
        f"{local_config.supabase_url}/storage/v1/object/info/documents/{path}",
        headers={
            "apikey": local_config.supabase_service_role_key,
            "Authorization": f"Bearer {local_config.supabase_service_role_key}",
        },
        timeout=30,
    )
    assert objeto.status_code == 200, objeto.text
    assert objeto.json()["name"] == path
    assert "passwd" not in objeto.json()["name"]

    confirmation = client.post(
        f"/api/v1/documents/{document_id}/file",
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert confirmation.status_code == 200, confirmation.text
    row = admin.rows("documents", {"id": f"eq.{document_id}", "select": "*"})[0]
    assert row["file_path"] == path
