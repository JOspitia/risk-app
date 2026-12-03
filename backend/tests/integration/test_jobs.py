"""HU-08 against PostgREST, RLS, and real Supabase RPCs."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration


def create_document(admin: SupabaseAdmin, user: IntegrationUser) -> str:
    document = admin.insert(
        "documents",
        {
            "user_id": user.id,
            "organization_id": user.organization_id,
            "file_name": "test.pdf",
            "sha256_hash": uuid.uuid4().hex * 2,
            "total_pages": 1,
            "processing_mode": "browser_local",
            "status": "in_progress",
        },
    )
    return str(document["id"])


def open_job(client: TestClient, user: IntegrationUser, document_id: str) -> dict:
    response = client.post(
        "/api/v1/jobs",
        json={"document_id": document_id},
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_report_is_monotonic_and_activity_is_idempotent(
    client: TestClient, test_user, admin: SupabaseAdmin
) -> None:
    user = test_user()
    job = open_job(client, user, create_document(admin, user))
    headers = {"Authorization": f"Bearer {user.token}"}
    activity = {
        "report_id": "chunk-1",
        "type": "chunk",
        "message": "Block 1 of 1 completed.",
        "start_page": 1,
        "end_page": 1,
        "duration_ms": 10,
    }
    report = {
        "status": "in_progress",
        "progress": 80,
        "current_step": "Block 1 of 1 analyzed. Pages 1-1.",
        "activities": [activity],
    }
    response = client.post(f"/api/v1/jobs/{job['id']}/progress", json=report, headers=headers)
    assert response.status_code == 200, response.text
    lower = client.post(
        f"/api/v1/jobs/{job['id']}/progress", json={**report, "progress": 20}, headers=headers
    )
    assert lower.status_code == 200
    current = client.get(f"/api/v1/jobs/{job['id']}", headers=headers).json()["data"]
    assert current["progress"] == 80
    assert [item["report_id"] for item in current["activities"]].count("chunk-1") == 1

    second = {**activity, "report_id": "chunk-2", "message": "Block 2 of 2 completed."}
    client.post(
        f"/api/v1/jobs/{job['id']}/progress",
        json={**report, "activities": [second]},
        headers=headers,
    ).raise_for_status()
    assert (
        len(client.get(f"/api/v1/jobs/{job['id']}", headers=headers).json()["data"]["activities"])
        == 2
    )


def test_another_user_cannot_report_job(
    client: TestClient, test_user, admin: SupabaseAdmin
) -> None:
    owner, other = test_user(), test_user()
    job = open_job(client, owner, create_document(admin, owner))
    response = client.post(
        f"/api/v1/jobs/{job['id']}/progress",
        json={"progress": 50, "activities": []},
        headers={"Authorization": f"Bearer {other.token}"},
    )
    assert response.status_code == 403
    assert admin.rows("jobs", {"id": f"eq.{job['id']}", "select": "progress"})[0]["progress"] == 0


def test_activity_rejects_document_text(
    client: TestClient, test_user, admin: SupabaseAdmin
) -> None:
    user = test_user()
    job = open_job(client, user, create_document(admin, user))
    response = client.post(
        f"/api/v1/jobs/{job['id']}/progress",
        json={
            "progress": 5,
            "activities": [{"report_id": "text", "type": "chunk", "message": "document text"}],
        },
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert response.status_code == 422


def test_expiration_and_retry_create_new_job(
    client: TestClient, test_user, admin: SupabaseAdmin
) -> None:
    user = test_user()
    document_id = create_document(admin, user)
    job = open_job(client, user, document_id)
    admin.update("jobs", {"id": f"eq.{job['id']}"}, {"last_heartbeat_at": "2000-01-01T00:00:00Z"})
    result = client.get(
        f"/api/v1/jobs/{job['id']}", headers={"Authorization": f"Bearer {user.token}"}
    )
    assert result.status_code == 200
    assert result.json()["data"]["status"] == "interrupted"
    assert any(item["type"] == "persistence" for item in result.json()["data"]["activities"])
    assert open_job(client, user, document_id)["id"] != job["id"]


def test_retry_limit_is_enforced(client: TestClient, test_user, admin: SupabaseAdmin) -> None:
    user = test_user()
    document_id = create_document(admin, user)
    for _ in range(3):
        admin.insert(
            "jobs",
            {
                "document_id": document_id,
                "user_id": user.id,
                "type": "analysis",
                "status": "interrupted",
                "progress": 25,
                "mode": "browser_local",
            },
        )
    response = client.post(
        "/api/v1/jobs",
        json={"document_id": document_id},
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert response.status_code == 409
    assert "retry limit" in response.json()["message"].lower()


def test_closed_job_rejects_progress(client: TestClient, test_user, admin: SupabaseAdmin) -> None:
    user = test_user()
    job = open_job(client, user, create_document(admin, user))
    admin.update("jobs", {"id": f"eq.{job['id']}"}, {"status": "completed", "progress": 100})
    response = client.post(
        f"/api/v1/jobs/{job['id']}/progress",
        json={"progress": 100, "activities": []},
        headers={"Authorization": f"Bearer {user.token}"},
    )
    assert response.status_code == 409


def test_server_calculates_duration_and_rejects_client_duration(
    client: TestClient, test_user, admin: SupabaseAdmin
) -> None:
    user = test_user()
    job = open_job(client, user, create_document(admin, user))
    headers = {"Authorization": f"Bearer {user.token}"}
    client.post(
        f"/api/v1/jobs/{job['id']}/progress",
        json={"progress": 0, "activities": []},
        headers=headers,
    ).raise_for_status()
    started = datetime.now(UTC) - timedelta(seconds=60)
    admin.update("jobs", {"id": f"eq.{job['id']}"}, {"started_at": started.isoformat()})
    invalid = client.post(
        f"/api/v1/jobs/{job['id']}/progress",
        json={"status": "error", "progress": 0, "duration_ms": 1, "activities": []},
        headers=headers,
    )
    assert invalid.status_code == 422
    closed = client.post(
        f"/api/v1/jobs/{job['id']}/progress",
        json={
            "status": "error",
            "progress": 0,
            "error_message": "Analysis failed in the browser.",
            "activities": [],
        },
        headers=headers,
    )
    assert closed.status_code == 200
    data = closed.json()["data"]
    finished = datetime.fromisoformat(data["finished_at"].replace("Z", "+00:00"))
    expected = int((finished - started).total_seconds() * 1000)
    assert abs(data["duration_ms"] - expected) <= 1


def test_user_cannot_insert_activity_directly(
    client: TestClient, test_user, admin: SupabaseAdmin, local_config
) -> None:
    user = test_user()
    job = open_job(client, user, create_document(admin, user))
    response = httpx.post(
        f"{local_config.supabase_url}/rest/v1/job_activities",
        headers={"apikey": local_config.supabase_anon_key, "Authorization": f"Bearer {user.token}"},
        json={
            "job_id": job["id"],
            "report_id": "direct",
            "type": "chunk",
            "message": "document text",
        },
        timeout=10,
    )
    assert response.status_code in (401, 403)


def test_list_jobs_only_returns_current_user_jobs(
    client: TestClient, test_user, admin: SupabaseAdmin
) -> None:
    user, other = test_user(), test_user()
    document_id = create_document(admin, user)
    open_job(client, user, document_id)
    open_job(client, other, create_document(admin, other))
    response = client.get(
        "/api/v1/jobs?limit=10", headers={"Authorization": f"Bearer {user.token}"}
    )
    assert response.status_code == 200
    assert len(response.json()["data"]) == 1
    assert response.json()["data"][0]["document_id"] == document_id
