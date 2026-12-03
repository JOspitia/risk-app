"""Persistence and isolation for the risk lifecycle (HU-13)."""

from __future__ import annotations

import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration


def _create_risk(
    admin: SupabaseAdmin,
    user: IntegrationUser,
    *,
    key: str = "risk-integration-1",
) -> str:
    document = admin.insert(
        "documents",
        {
            "user_id": user.id,
            "organization_id": user.organization_id,
            "file_name": "report-risks.pdf",
            "sha256_hash": uuid.uuid4().hex * 2,
            "total_pages": 3,
            "size_bytes": 128,
            "mime_type": "application/pdf",
            "processing_mode": "browser_local",
            "status": "completed",
            "service": "API",
            "service_version": "2",
            "evaluation_name": "Integration pentest",
            "default_owner_name": "Integration owner",
        },
    )
    risk = admin.insert(
        "risks",
        {
            "document_id": document["id"],
            "key": key,
            "title": "Integration finding",
            "description": "Extracted description",
            "confidence": "high",
            "evidence": {"pages": [3], "quote": "Evidence quote"},
            "data": {"code": "C.1", "service": "API", "service_version": "2"},
        },
    )
    return str(risk["id"])


def test_risk_management_records_history_and_follow_up(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    analyst = test_user(role="analyst")
    risk_id = _create_risk(admin, analyst)
    headers = {"Authorization": f"Bearer {analyst.token}"}

    risk_list = client.get("/api/v1/risks?service=API", headers=headers)
    assert risk_list.status_code == 200, risk_list.text
    assert risk_list.json()["data"][0]["key"] == "risk-integration-1"
    assert risk_list.json()["data"][0]["document_name"] == "report-risks.pdf"
    assert risk_list.json()["data"][0]["status"] == "open"
    assert risk_list.json()["data"][0]["assignee"] == "Integration owner"

    search_by_code = client.get("/api/v1/risks?search=C.1", headers=headers)
    assert search_by_code.status_code == 200, search_by_code.text
    assert search_by_code.json()["total"] == 1
    assert search_by_code.json()["data"][0]["data"]["code"] == "C.1"

    invalid_closure = client.put(
        f"/api/v1/risks/{risk_id}",
        headers=headers,
        json={"status": "closed"},
    )
    assert invalid_closure.status_code == 422, invalid_closure.text
    invalid_acceptance = client.put(
        f"/api/v1/risks/{risk_id}",
        headers=headers,
        json={"status": "accepted", "decision": None},
    )
    assert invalid_acceptance.status_code == 422, invalid_acceptance.text

    update_response = client.put(
        f"/api/v1/risks/{risk_id}",
        headers=headers,
        json={
            "status": "in_remediation",
            "assignee": "remediator@example.com",
            "target_date": "2099-01-01",
            "decision": None,
            "decision_at": None,
            "notes": "Assigned for remediation",
            "history_note": "Remediation assigned",
            "title": "Tampered title",
            "key": "tampered-key",
        },
    )
    assert update_response.status_code == 200, update_response.text
    assert update_response.json()["data"]["document_name"] == "report-risks.pdf"

    followup = client.post(
        f"/api/v1/risks/{risk_id}/follow-ups",
        headers=headers,
        json={"note": "Reviewed the remediation plan"},
    )
    assert followup.status_code == 200, followup.text
    pending_follow_ups = client.get("/api/v1/risks/follow-ups", headers=headers)
    assert pending_follow_ups.status_code == 200, pending_follow_ups.text
    assert all(risk["id"] != risk_id for risk in pending_follow_ups.json()["data"])
    details = client.get(f"/api/v1/risks/{risk_id}", headers=headers)
    assert details.status_code == 200, details.text
    history = details.json()["data"]["history"]
    assert details.json()["data"]["risk"]["title"] == "Integration finding"
    assert details.json()["data"]["risk"]["evidence"]["quote"] == "Evidence quote"
    assert {event["type"] for event in history} == {
        "followup",
        "assignment",
        "status",
    }
    assert all(event["user_id"] == analyst.id for event in history)
    assert all(event["user_name"] == "Ana Integration Test" for event in history)
    assert all(event["created_at"] for event in history)

    accepted_risk_id = _create_risk(admin, analyst, key="risk-accepted-overdue")
    expired_acceptance = client.put(
        f"/api/v1/risks/{accepted_risk_id}",
        headers=headers,
        json={
            "status": "accepted",
            "assignee": "remediator@example.com",
            "target_date": "2099-01-01",
            "decision": "acceptance",
            "decision_at": "2000-01-01",
            "notes": "Expired acceptance",
            "history_note": "The acceptance has expired",
        },
    )
    assert expired_acceptance.status_code == 200, expired_acceptance.text
    pending_follow_ups = client.get("/api/v1/risks/follow-ups", headers=headers)
    assert any(risk["id"] == accepted_risk_id for risk in pending_follow_ups.json()["data"])
    acceptances = client.get("/api/v1/risks/acceptances", headers=headers)
    assert any(risk["id"] == accepted_risk_id for risk in acceptances.json()["data"])
    summary = client.get("/api/v1/risks/summary", headers=headers)
    assert summary.status_code == 200, summary.text
    assert summary.json()["data"]["open"] == 2
    assert summary.json()["data"]["pending_follow_ups"] == 1
    assert summary.json()["data"]["current_acceptances"] == 0


def test_user_without_permission_cannot_manage_risks_or_view_another_team(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    owner = test_user(role="analyst")
    auditor = test_user(role="auditor")
    risk_id = _create_risk(admin, owner)
    headers = {"Authorization": f"Bearer {auditor.token}"}

    risk_list = client.get("/api/v1/risks", headers=headers)
    assert risk_list.status_code == 200, risk_list.text
    assert risk_list.json()["data"] == []
    details = client.get(f"/api/v1/risks/{risk_id}", headers=headers)
    assert details.status_code == 404, details.text
    update_response = client.put(
        f"/api/v1/risks/{risk_id}",
        headers=headers,
        json={"status": "closed", "history_note": "Closure"},
    )
    assert update_response.status_code == 403, update_response.text
    row = admin.rows("risks", {"id": f"eq.{risk_id}", "select": "status"})
    assert row[0]["status"] == "open"


def test_pentest_follow_up_groups_vulnerabilities_and_saves_recipients(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    smtp_server,
) -> None:
    analyst = test_user(role="analyst")
    risk_id = _create_risk(admin, analyst, key="follow-up-pentest-1")
    risk = admin.rows("risks", {"id": f"eq.{risk_id}", "select": "document_id"})[0]
    response = client.post(
        "/api/v1/risks/follow-ups/pentest",
        headers={"Authorization": f"Bearer {analyst.token}"},
        json={
            "document_id": risk["document_id"],
            "risk_ids": [risk_id],
            "note": "Please provide an updated remediation plan.",
            "recipients": ["security@example.com", "owner@example.com"],
        },
    )
    assert response.status_code == 200, response.text
    follow_up_id = response.json()["data"]["follow_up_id"]
    rows = admin.rows(
        "pentest_followups",
        {"id": f"eq.{follow_up_id}", "select": "document_id,note,recipients,email_status"},
    )
    assert rows[0]["document_id"] == risk["document_id"]
    assert rows[0]["note"] == "Please provide an updated remediation plan."
    assert rows[0]["recipients"] == ["security@example.com", "owner@example.com"]
    assert rows[0]["email_status"] == "sent"
    assert "Follow-up -" in smtp_server.latest_message()
    assert "Please provide an updated remediation plan." in smtp_server.latest_message()
    risk_list = client.get(
        f"/api/v1/risks/follow-ups/pentest?document_id={risk['document_id']}",
        headers={"Authorization": f"Bearer {analyst.token}"},
    )
    assert risk_list.status_code == 200, risk_list.text
    assert risk_list.json()["data"][0]["vulnerabilities"][0]["risk_id"] == risk_id


def test_private_pdf_responses_are_associated_with_vulnerability_and_pentest(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
    local_config,
) -> None:
    analyst = test_user(role="analyst")
    risk_id = _create_risk(admin, analyst, key="response-pdf")
    path = f"{analyst.id}/{risk_id}/{uuid.uuid4()}.pdf"
    upload = httpx.post(
        f"{local_config.supabase_url}/storage/v1/object/responses/{path}",
        headers={
            "apikey": local_config.supabase_anon_key,
            "Authorization": f"Bearer {analyst.token}",
            "Content-Type": "application/pdf",
            "x-upsert": "false",
        },
        content=b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF",
    )
    assert upload.status_code in (200, 201), upload.text
    headers = {"Authorization": f"Bearer {analyst.token}"}
    registration = client.post(
        f"/api/v1/risks/{risk_id}/responses",
        headers=headers,
        json={"file_path": path, "file_name": "remediation.pdf", "size_bytes": 48},
    )
    assert registration.status_code == 200, registration.text
    individual_responses = client.get(f"/api/v1/risks/{risk_id}/responses", headers=headers)
    assert individual_responses.status_code == 200, individual_responses.text
    assert individual_responses.json()["data"][0]["file_name"] == "remediation.pdf"
    risk = admin.rows("risks", {"id": f"eq.{risk_id}", "select": "document_id"})[0]
    pentest = client.get(f"/api/v1/risks/pentest/{risk['document_id']}/responses", headers=headers)
    assert pentest.status_code == 200, pentest.text
    assert pentest.json()["data"][0]["key"] == "C.1"

    document_id = risk["document_id"]
    pentest_path = f"{analyst.id}/pentest/{document_id}/{uuid.uuid4()}.pdf"
    pentest_upload = httpx.post(
        f"{local_config.supabase_url}/storage/v1/object/responses/{pentest_path}",
        headers={
            "apikey": local_config.supabase_anon_key,
            "Authorization": f"Bearer {analyst.token}",
            "Content-Type": "application/pdf",
            "x-upsert": "false",
        },
        content=b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF",
    )
    assert pentest_upload.status_code in (200, 201), pentest_upload.text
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
    pentest_listing = client.get(
        f"/api/v1/risks/pentest/{document_id}/response-files", headers=headers
    )
    assert pentest_listing.status_code == 200, pentest_listing.text
    assert pentest_listing.json()["data"][0]["file_name"] == "pentest-response.pdf"
