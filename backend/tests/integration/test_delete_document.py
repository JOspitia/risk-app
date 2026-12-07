"""Deletion of a document, private file, and dependent data (HU-12)."""

from __future__ import annotations

import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters.storage.supabase import SupabasePrivateFile
from app.domain.errors import ServiceUnavailableError

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration


def _register(client: TestClient, user: IntegrationUser, file_hash: str) -> dict[str, str]:
    """Register a document and return its response data."""
    response = client.post(
        "/api/v1/documents",
        json={
            "file_name": "deletable-report.pdf",
            "sha256": file_hash,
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
    upload = httpx.post(
        f"{local_config.supabase_url}/storage/v1/object/documents/{data['path']}",
        content=file,
        headers={
            "apikey": local_config.supabase_anon_key,
            "Authorization": f"Bearer {user.token}",
            "Content-Type": "application/pdf",
        },
        timeout=30,
    )
    assert upload.status_code in (200, 201), upload.text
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
    other_organization = test_user()
    data = _register(client, owner, "a" * 64)
    _upload_and_confirm(client, owner, data, local_config)
    document_id = data["document_id"]

    foreign_user = client.delete(
        f"/api/v1/documents/{document_id}",
        headers={"Authorization": f"Bearer {other_organization.token}"},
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
        {"job_id": job["id"], "report_id": "step-1", "type": "chunk"},
    )
    admin.insert(
        "shared_documents",
        {"document_id": document_id, "user_id": reader.id, "shared_by_user_id": owner.id},
    )

    link = client.get(
        f"/api/v1/documents/{document_id}/download",
        headers={"Authorization": f"Bearer {owner.token}"},
    )
    assert link.status_code == 200, link.text
    signed_url = link.json()["data"]["signed_url"]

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
    old_url = httpx.get(signed_url, timeout=30)
    assert old_url.status_code == 400
    assert old_url.json().get("statusCode") == "404"

    second_deletion = client.delete(
        f"/api/v1/documents/{document_id}",
        headers={"Authorization": f"Bearer {owner.token}"},
    )
    assert second_deletion.status_code == 404, second_deletion.text
    listing = client.get(
        "/api/v1/documents",
        params={"scope": "my_documents"},
        headers={"Authorization": f"Bearer {owner.token}"},
    )
    assert listing.status_code == 200, listing.text
    assert document_id not in {
        document["document_id"] for document in listing.json()["data"]["documents"]
    }

    # The partial index releases the hash when the tombstone is set.
    new_upload = _register(client, owner, "a" * 64)
    assert new_upload["document_id"] != document_id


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

    admin_deletion = client.delete(
        f"/api/v1/documents/{data['document_id']}",
        headers={"Authorization": f"Bearer {administrator.token}"},
    )
    assert admin_deletion.status_code == 200, admin_deletion.text


def _upload_response(
    local_config,
    token: str,
    path: str,
) -> None:
    """Upload a PDF response into the `responses` bucket."""
    upload = httpx.post(
        f"{local_config.supabase_url}/storage/v1/object/responses/{path}",
        headers={
            "apikey": local_config.supabase_anon_key,
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/pdf",
            "x-upsert": "false",
        },
        content=b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF",
        timeout=30,
    )
    assert upload.status_code in (200, 201), upload.text


def test_deletion_removes_the_pdf_responses_of_the_report(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config,
) -> None:
    """Deleting a report deletes the PDF responses of its findings and of the pentest.

    The objects of the `responses` bucket used to survive the deletion of the
    report: the rows cascaded, the files stayed in Storage forever (gate 13.1
    and 13.5 of `CHECKLIST.md`).
    """
    owner = test_user(role="admin")
    data = _register(client, owner, "c" * 64)
    _upload_and_confirm(client, owner, data, local_config)
    document_id = data["document_id"]
    risk = admin.insert(
        "risks",
        {
            "document_id": document_id,
            "key": "C.1",
            "title": "Finding with a response",
            "description": "Description",
            "confidence": "high",
            "data": {"code": "C.1"},
            "detected_in_analysis": True,
        },
    )
    headers = {"Authorization": f"Bearer {owner.token}"}

    finding_path = f"{owner.id}/{risk['id']}/{uuid.uuid4()}.pdf"
    _upload_response(local_config, owner.token, finding_path)
    finding_registration = client.post(
        f"/api/v1/risks/{risk['id']}/responses",
        headers=headers,
        json={
            "file_path": finding_path,
            "file_name": "finding-response.pdf",
            "size_bytes": 48,
        },
    )
    assert finding_registration.status_code == 200, finding_registration.text

    pentest_path = f"{owner.id}/pentest/{document_id}/{uuid.uuid4()}.pdf"
    _upload_response(local_config, owner.token, pentest_path)
    pentest_registration = client.post(
        f"/api/v1/risks/pentest/{document_id}/response-files",
        headers=headers,
        json={
            "file_path": pentest_path,
            "file_name": "pentest-response.pdf",
            "size_bytes": 48,
        },
    )
    assert pentest_registration.status_code == 200, pentest_registration.text

    deletion = client.delete(f"/api/v1/documents/{document_id}", headers=headers)
    assert deletion.status_code == 200, deletion.text

    assert admin.rows("risk_responses", {"risk_id": f"eq.{risk['id']}"}) == []
    assert admin.rows("pentest_responses", {"document_id": f"eq.{document_id}"}) == []
    for path in (finding_path, pentest_path):
        info = httpx.get(
            f"{local_config.supabase_url}/storage/v1/object/info/responses/{path}",
            headers={
                "apikey": local_config.supabase_service_role_key,
                "Authorization": f"Bearer {local_config.supabase_service_role_key}",
            },
            timeout=30,
        )
        assert info.status_code == 400, info.text
        assert info.json().get("statusCode") == "404"


def test_a_failing_response_file_keeps_the_report_and_is_audited(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config,
    monkeypatch,
) -> None:
    """A storage outage during the deletion keeps the report, and is audited.

    The answer is 503, not 500: the process has not failed and the caller
    can repeat the deletion (`SKILL.md` 12.6). The report is still there, the
    response is still there, and the failed attempt is in the audit log.

    The second attempt completes the deletion: the deletion of an object is
    idempotent, so a failure does not leave the report in a state from which
    it can never be deleted.
    """
    owner = test_user(role="admin")
    data = _register(client, owner, "d" * 64)
    _upload_and_confirm(client, owner, data, local_config)
    document_id = data["document_id"]
    risk = admin.insert(
        "risks",
        {
            "document_id": document_id,
            "key": "D.1",
            "title": "Finding with a response that cannot be deleted",
            "description": "Description",
            "confidence": "high",
            "data": {"code": "D.1"},
            "detected_in_analysis": True,
        },
    )
    headers = {"Authorization": f"Bearer {owner.token}"}

    path = f"{owner.id}/{risk['id']}/{uuid.uuid4()}.pdf"
    _upload_response(local_config, owner.token, path)
    registration = client.post(
        f"/api/v1/risks/{risk['id']}/responses",
        headers=headers,
        json={
            "file_path": path,
            "file_name": "finding-response.pdf",
            "size_bytes": 48,
        },
    )
    assert registration.status_code == 200, registration.text

    original_request = SupabasePrivateFile._request

    async def failing_request(self, method, route, body=None, no_file="The file does not exist"):
        """The storage of the `responses` bucket does not answer."""
        if self._bucket == "responses":
            raise ServiceUnavailableError("Storage did not respond")
        return await original_request(self, method, route, body, no_file)

    monkeypatch.setattr(SupabasePrivateFile, "_request", failing_request)

    deletion = client.delete(f"/api/v1/documents/{document_id}", headers=headers)
    assert deletion.status_code == 503, deletion.text
    assert deletion.json()["errors"][0]["code"] == "service_unavailable"

    # The report is not deleted, and its response is still there.
    row = admin.rows(
        "documents",
        {"id": f"eq.{document_id}", "select": "deleted_at"},
    )[0]
    assert row["deleted_at"] is None
    assert admin.rows("risk_responses", {"risk_id": f"eq.{risk['id']}"}) != []
    info = httpx.get(
        f"{local_config.supabase_url}/storage/v1/object/info/responses/{path}",
        headers={
            "apikey": local_config.supabase_service_role_key,
            "Authorization": f"Bearer {local_config.supabase_service_role_key}",
        },
        timeout=30,
    )
    assert info.status_code == 200, info.text

    # The failed attempt is in the audit log.
    events = admin.rows(
        "audit_log",
        {"action": "eq.document.delete_failed", "entity_id": f"eq.{document_id}"},
    )
    assert events, "the failed attempt was not recorded"

    # The second attempt completes the deletion.
    monkeypatch.undo()
    retry = client.delete(f"/api/v1/documents/{document_id}", headers=headers)
    assert retry.status_code == 200, retry.text
    assert admin.rows("risk_responses", {"risk_id": f"eq.{risk['id']}"}) == []
    deleted = httpx.get(
        f"{local_config.supabase_url}/storage/v1/object/info/responses/{path}",
        headers={
            "apikey": local_config.supabase_service_role_key,
            "Authorization": f"Bearer {local_config.supabase_service_role_key}",
        },
        timeout=30,
    )
    assert deleted.status_code == 400, deleted.text


def test_another_organization_cannot_delete_or_reach_the_response_objects(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config,
) -> None:
    """The response objects of a report are isolated, like the report itself."""
    owner = test_user(role="admin")
    data = _register(client, owner, "e" * 64)
    _upload_and_confirm(client, owner, data, local_config)
    document_id = data["document_id"]
    risk = admin.insert(
        "risks",
        {
            "document_id": document_id,
            "key": "E.1",
            "title": "Finding with a response of another organization",
            "description": "Description",
            "confidence": "high",
            "data": {"code": "E.1"},
            "detected_in_analysis": True,
        },
    )
    headers = {"Authorization": f"Bearer {owner.token}"}
    path = f"{owner.id}/{risk['id']}/{uuid.uuid4()}.pdf"
    _upload_response(local_config, owner.token, path)
    registration = client.post(
        f"/api/v1/risks/{risk['id']}/responses",
        headers=headers,
        json={
            "file_path": path,
            "file_name": "finding-response.pdf",
            "size_bytes": 48,
        },
    )
    assert registration.status_code == 200, registration.text

    # A user of another organization does not see the report at all.
    stranger = test_user(role="admin")
    rejection = client.delete(
        f"/api/v1/documents/{document_id}",
        headers={"Authorization": f"Bearer {stranger.token}"},
    )
    assert rejection.status_code == 404, rejection.text

    # And it cannot remove the object directly: the policy of the bucket
    # belongs to the document and to its organization.
    direct = httpx.request(
        "DELETE",
        f"{local_config.supabase_url}/storage/v1/object/responses",
        headers={
            "apikey": local_config.supabase_anon_key,
            "Authorization": f"Bearer {stranger.token}",
        },
        json={"prefixes": [path]},
        timeout=30,
    )
    assert direct.status_code == 200, direct.text
    info = httpx.get(
        f"{local_config.supabase_url}/storage/v1/object/info/responses/{path}",
        headers={
            "apikey": local_config.supabase_service_role_key,
            "Authorization": f"Bearer {local_config.supabase_service_role_key}",
        },
        timeout=30,
    )
    assert info.status_code == 200, info.text
