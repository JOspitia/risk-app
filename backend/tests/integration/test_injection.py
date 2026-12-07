"""The hostile-input suite: no 500 responses and no destroyed data (Gate 8).

Every request goes through the public HTTP interface. The suite covers the
five families of hostile input the gate names: SQL injection, XSS, Unicode,
oversized input, and wrong types.

"Not 500" is not enough, so the suite also asserts the **cleanup**:
the documents created before the hostile batch are still there, with the same
values, and the table still accepts a new row after the batch.
"""

from __future__ import annotations

import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration

SQL_INJECTION = [
    "'; DROP TABLE documents; --",
    "' OR '1'='1",
    "1' UNION SELECT null, null --",
    "admin'--",
    "%27%20OR%20%271%27%3D%271",
]

XSS = [
    "<script>alert('xss')</script>",
    "<img src=x onerror=alert(1)>",
    "javascript:alert(document.cookie)",
    '"><svg/onload=alert(1)>',
]

UNICODE = [
    "Informe de seguridad — 日本語 🔒 Ωμέγα",
    "تقرير الاختبار",
    "report\u200b\u202e.pdf",
    "r\u00e9sum\u00e9 \u2013 na\u00efve \u2013 \u6587\u4ef6.pdf",
]

WRONG_TYPES = [
    {"total_pages": "abc"},
    {"total_pages": 1.5},
    {"total_pages": None},
    {"size_bytes": "big"},
    {"size_bytes": True},
    {"sha256": 12345},
    {"mime_type": ["application/pdf"]},
    {"default_owner_email": {"email": "owner@example.com"}},
    {"service": {"name": "service"}},
]


def _headers(user: IntegrationUser) -> dict[str, str]:
    """The authentication header of a test user."""
    return {"Authorization": f"Bearer {user.token}"}


def _body(**changes: object) -> dict[str, object]:
    """Build a document registration body with a unique hash."""
    body: dict[str, object] = {
        "file_name": "hostile-report.pdf",
        "sha256": uuid.uuid4().hex * 2,
        "total_pages": 1,
        "size_bytes": 1024,
        "mime_type": "application/pdf",
        "service": "Example service",
        "service_version": "1.0",
        "evaluation_name": "Hostile report",
        "default_owner_name": "Test Owner",
        "default_owner_email": "owner@example.com",
    }
    body.update(changes)
    return body


def _hostile_requests(
    client: TestClient,
    user: IntegrationUser,
) -> list[tuple[str, httpx.Response]]:
    """Send every hostile request and return the label and the response."""
    requests: list[tuple[str, httpx.Response]] = []

    # SQL injection in the metadata fields.
    for value in SQL_INJECTION:
        response = client.post(
            "/api/v1/documents",
            json=_body(file_name=value, service=value, evaluation_name=value),
            headers=_headers(user),
        )
        requests.append((f"sql-injection:{value[:24]}", response))

    # XSS in the metadata fields.
    for value in XSS:
        response = client.post(
            "/api/v1/documents",
            json=_body(file_name=value, service=value, evaluation_name=value),
            headers=_headers(user),
        )
        requests.append((f"xss:{value[:24]}", response))

    # Unicode text, including bidirectional and zero-width characters.
    for value in UNICODE:
        response = client.post(
            "/api/v1/documents",
            json=_body(file_name=value, service=value, evaluation_name=value),
            headers=_headers(user),
        )
        requests.append((f"unicode:{value[:24]}", response))

    # Oversized input.
    oversized = [
        {"file_name": "a" * 5_000},
        {"service": "b" * 100_000},
        {"evaluation_name": "c" * 5_000},
        {"default_owner_name": "d" * 5_000},
    ]
    for changes in oversized:
        response = client.post(
            "/api/v1/documents",
            json=_body(**changes),
            headers=_headers(user),
        )
        requests.append((f"oversized:{sorted(changes)[0]}", response))

    # Wrong types.
    for changes in WRONG_TYPES:
        response = client.post(
            "/api/v1/documents",
            json=_body(**changes),
            headers=_headers(user),
        )
        requests.append((f"wrong-type:{sorted(changes)[0]}", response))

    # A body that is not an object at all.
    for payload in ([], "a string", 42, None):
        response = client.post(
            "/api/v1/documents",
            json=payload,
            headers=_headers(user),
        )
        requests.append((f"wrong-body:{type(payload).__name__}", response))

    # SQL injection in the path, in the query, and in the sign-in body.
    requests.append(
        (
            "sql-injection:path",
            client.get(
                "/api/v1/documents/1'%20OR%20'1'='1",
                headers=_headers(user),
            ),
        )
    )
    requests.append(
        (
            "sql-injection:query",
            client.get(
                "/api/v1/documents",
                params={"status": "' OR 1=1--", "scope": "my_documents"},
                headers=_headers(user),
            ),
        )
    )
    requests.append(
        (
            "sql-injection:token",
            client.get(
                "/api/v1/auth/me",
                headers={"Authorization": "Bearer '; DROP TABLE profiles; --"},
            ),
        )
    )

    # Hostile values in the job progress endpoint.
    requests.append(
        (
            "sql-injection:progress",
            client.post(
                "/api/v1/jobs/33333333-3333-4333-8333-333333333333/progress",
                json={
                    "status": "'; DROP TABLE jobs; --",
                    "progress": "abc",
                    "current_step": "<script>alert(1)</script>",
                    "activities": [
                        {
                            "report_id": "'; DROP TABLE jobs; --",
                            "type": "chunk",
                            "message": "'; DROP TABLE jobs; --",
                            "start_page": 1,
                            "end_page": 1,
                            "duration_ms": 10,
                        }
                    ],
                },
                headers=_headers(user),
            ),
        )
    )
    requests.append(
        (
            "oversized:activities",
            client.post(
                "/api/v1/jobs/33333333-3333-4333-8333-333333333333/progress",
                json={
                    "status": "in_progress",
                    "progress": 10,
                    "activities": [
                        {
                            "report_id": f"report-{index}",
                            "type": "chunk",
                            "message": "Block 1 of 1 completed.",
                            "start_page": 1,
                            "end_page": 1,
                            "duration_ms": 1,
                        }
                        for index in range(1_000)
                    ],
                },
                headers=_headers(user),
            ),
        )
    )

    # A body the route does not declare, on a destructive method.
    requests.append(
        (
            "sql-injection:delete-body",
            client.request(
                "DELETE",
                "/api/v1/documents/44444444-4444-4444-8444-444444444444",
                json={"file_name": "'; DROP TABLE documents; --"},
                headers=_headers(user),
            ),
        )
    )

    # A body that is not valid UTF-8.
    requests.append(
        (
            "invalid-utf8",
            client.post(
                "/api/v1/documents",
                content=b'{"file_name": "\xff\xfe broken.pdf"}',
                headers={**_headers(user), "Content-Type": "application/json"},
            ),
        )
    )
    # A body that is not valid JSON.
    requests.append(
        (
            "malformed-json",
            client.post(
                "/api/v1/documents",
                content=b'{"file_name": ',
                headers={**_headers(user), "Content-Type": "application/json"},
            ),
        )
    )

    return requests


def test_hostile_input_never_returns_a_server_error(
    client: TestClient,
    test_user,
) -> None:
    """No hostile input produces a 500 response."""
    user = test_user()

    for label, response in _hostile_requests(client, user):
        assert response.status_code < 500, (
            f"{label} answered {response.status_code}: {response.text[:300]}"
        )


def test_hostile_input_keeps_the_error_envelope(
    client: TestClient,
    test_user,
) -> None:
    """A rejected request answers with the standard envelope, not a bare error."""
    user = test_user()

    response = client.post(
        "/api/v1/documents",
        json=_body(total_pages="abc"),
        headers=_headers(user),
    )

    assert response.status_code == 422, response.text
    body = response.json()
    assert body["success"] is False
    assert body["errors"][0]["code"] == "request_validation_error"


def test_hostile_input_destroys_no_data(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """The rows written before the hostile batch survive it, and the table lives."""
    user = test_user()

    canary = client.post(
        "/api/v1/documents",
        json=_body(file_name="canary-report.pdf", total_pages=7),
        headers=_headers(user),
    )
    assert canary.status_code == 201, canary.text
    canary_id = canary.json()["data"]["document_id"]

    for label, response in _hostile_requests(client, user):
        assert response.status_code < 500, (
            f"{label} answered {response.status_code}: {response.text[:300]}"
        )

    # The canary is still there, with the same values.
    detail = client.get(f"/api/v1/documents/{canary_id}", headers=_headers(user))
    assert detail.status_code == 200, detail.text
    assert detail.json()["data"]["file_name"] == "canary-report.pdf"
    assert detail.json()["data"]["total_pages"] == 7

    # The table still exists: it accepts a new row and returns it.
    survivor = client.post(
        "/api/v1/documents",
        json=_body(file_name="survivor-report.pdf"),
        headers=_headers(user),
    )
    assert survivor.status_code == 201, survivor.text
    survivor_id = survivor.json()["data"]["document_id"]
    read_back = client.get(f"/api/v1/documents/{survivor_id}", headers=_headers(user))
    assert read_back.status_code == 200, read_back.text
    assert read_back.json()["data"]["file_name"] == "survivor-report.pdf"

    # The rows are in the table, not only in the response.
    rows = admin.rows(
        "documents",
        {"id": f"in.({canary_id},{survivor_id})", "select": "id,file_name,total_pages"},
    )
    assert {row["id"] for row in rows} == {canary_id, survivor_id}
    assert {row["file_name"] for row in rows} == {
        "canary-report.pdf",
        "survivor-report.pdf",
    }

    # The session still works: nothing was dropped or locked.
    listing = client.get(
        "/api/v1/documents",
        params={"scope": "my_documents", "size": 100},
        headers=_headers(user),
    )
    assert listing.status_code == 200, listing.text
    listed = {document["document_id"] for document in listing.json()["data"]["documents"]}
    assert {canary_id, survivor_id} <= listed


def test_the_hostile_text_is_stored_as_data(
    client: TestClient,
    test_user,
) -> None:
    """A hostile string is stored verbatim, never executed."""
    user = test_user()
    payload = "'; DROP TABLE documents; --"

    created = client.post(
        "/api/v1/documents",
        json=_body(file_name=payload, service=payload),
        headers=_headers(user),
    )

    assert created.status_code == 201, created.text
    document_id = created.json()["data"]["document_id"]

    detail = client.get(f"/api/v1/documents/{document_id}", headers=_headers(user))
    assert detail.status_code == 200, detail.text
    data = detail.json()["data"]
    assert data["service"] == payload
    assert "DROP" in data["file_name"]
    # The API answers with JSON: the value is data, never markup.
    assert detail.headers["content-type"].startswith("application/json")
