"""Public saved-view API tests through the real app and JWT data adapter."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.main import create_app

from .conftest import ORGANIZATION_ID, TEST_URL, USER_ID, FakeDatabase

pytestmark = pytest.mark.unit
ROUTE = "/api/v1/risks/saved-views"
FILTERS = {"report_search": "Gateway", "finding_search": "TLS", "finding_status": "open"}
BODY: dict[str, Any] = {"name": "Gateway review", "filters": FILTERS}


@pytest.fixture
def saved_view_client(database: FakeDatabase, test_config: Config) -> Iterator[TestClient]:
    rows: list[dict[str, Any]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if not request.url.path.endswith("/saved_risk_views"):
            return database.handle(request)
        assert request.headers["Authorization"].startswith("Bearer ")
        assert request.headers["apikey"] == test_config.supabase_anon_key
        if request.method == "POST":
            row = json.loads(request.content)
            assert row["user_id"] == USER_ID
            assert row["organization_id"] == ORGANIZATION_ID
            rows.append(row)
            return httpx.Response(201)
        params = request.url.params
        assert params["user_id"] == f"eq.{USER_ID}"
        assert params["organization_id"] == f"eq.{ORGANIZATION_ID}"
        if request.method == "PATCH":
            selected = [row for row in rows if params["id"] == f"eq.{row['id']}"]
            changes = json.loads(request.content)
            assert set(changes) == {"name", "report_search", "finding_search", "finding_status"}
            for row in selected:
                row.update(changes)
            total = len(selected)
            return httpx.Response(204, headers={"Content-Range": f"*/{total}"})
        assert request.method == "GET"
        assert params["order"] == "name.asc,id.asc"
        offset, limit = int(params["offset"]), int(params["limit"])
        columns = params["select"].split(",")
        ordered = sorted(rows, key=lambda row: (row["name"], row["id"]))
        return httpx.Response(
            200,
            headers={"Content-Range": f"*/{len(rows)}"},
            json=[
                {column: row[column] for column in columns}
                for row in ordered[offset : offset + limit]
            ],
        )

    http = httpx.AsyncClient(
        base_url=f"{TEST_URL}/rest/v1/",
        headers={"apikey": test_config.supabase_anon_key},
        transport=httpx.MockTransport(handle),
    )
    with TestClient(create_app(config=test_config, http_client=http)) as client:
        yield client


@pytest.fixture
def headers(test_token: Callable[..., str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {test_token()}"}


def assert_error(
    response: httpx.Response, status: int, code: str, message: str, detail: str | None = None
) -> None:
    assert response.status_code == status
    body = response.json()
    assert datetime.fromisoformat(body.pop("timestamp")).utcoffset() is not None
    assert body == {
        "success": False,
        "message": message,
        "data": None,
        "errors": [{"code": code, "detail": detail or message}],
    }


def test_named_views_persist_and_change_only_by_id(
    saved_view_client: TestClient, headers: dict[str, str], test_token: Callable[..., str]
) -> None:
    empty = saved_view_client.get(ROUTE, headers=headers)
    assert empty.status_code == 200
    assert empty.json()["data"] == []
    assert empty.json()["total"] == 0
    response = saved_view_client.post(ROUTE, headers=headers, json=BODY)
    assert response.status_code == 201
    body = response.json()
    assert datetime.fromisoformat(body.pop("timestamp")).utcoffset() is not None
    original = {"id": body["data"]["id"], **BODY}
    assert body == {"success": True, "message": "OK", "data": original, "errors": None}

    # A fresh JWT for the same actor can reopen the view. Editing a local copy does not save it.
    fresh_headers = {"Authorization": f"Bearer {test_token(session_id=str(uuid4()))}"}
    draft = {"name": "Changed name", "filters": {**FILTERS, "finding_status": None}}
    read = saved_view_client.get(ROUTE, headers=fresh_headers)
    assert read.status_code == 200
    listing = read.json()
    assert datetime.fromisoformat(listing.pop("timestamp")).utcoffset() is not None
    assert listing == {
        "success": True,
        "message": "OK",
        "data": [original],
        "errors": None,
        "page": 1,
        "size": 20,
        "total": 1,
        "totalPages": 1,
        "hasNext": False,
        "hasPrevious": False,
    }
    path = f"{ROUTE}/{original['id']}"
    response = saved_view_client.put(path, headers=fresh_headers, json=draft)
    assert response.status_code == 200
    updated = {"id": original["id"], **draft}
    assert response.json()["data"] == updated
    assert saved_view_client.get(ROUTE, headers=headers).json()["data"] == [updated]
    missing = saved_view_client.put(f"{ROUTE}/{uuid4()}", headers=headers, json=draft)
    assert_error(missing, 404, "not_found", "Saved risk view not found")
    assert saved_view_client.get(ROUTE, headers=headers).json()["data"] == [updated]


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"name": "  "}, "name"),
        ({"name": "x" * 121}, "name"),
        ({"filters": {**FILTERS, "report_search": "x" * 257}}, "report_search"),
        ({"filters": {**FILTERS, "finding_search": ["TLS"]}}, "finding_search"),
        ({"filters": {**FILTERS, "finding_status": "all"}}, "finding_status"),
        ({"filters": {"report_search": ""}}, "finding_search, finding_status"),
        ({"filters": {**FILTERS, "assignee": "Owner"}}, "assignee"),
        ({"filters": {**FILTERS, "overdue": True}}, "overdue"),
        ({"filters": {**FILTERS, "findings": []}}, "findings"),
        ({"document_text": "Synthetic"}, "document_text"),
        ({"organization_id": ORGANIZATION_ID}, "organization_id"),
    ],
)
def test_invalid_create_and_update_do_not_change_saved_views(
    saved_view_client: TestClient, headers: dict[str, str], changes: dict[str, Any], field: str
) -> None:
    create = saved_view_client.post(ROUTE, headers=headers, json=BODY)
    assert create.status_code == 201
    view = create.json()["data"]
    for response in (
        saved_view_client.post(ROUTE, headers=headers, json={**BODY, **changes}),
        saved_view_client.put(f"{ROUTE}/{view['id']}", headers=headers, json={**BODY, **changes}),
    ):
        assert_error(
            response,
            422,
            "request_validation_error",
            "The request is not valid",
            f"Invalid fields: {field}",
        )
    response = saved_view_client.get(ROUTE, headers=headers)
    assert response.status_code == 200
    assert response.json()["data"] == [view]
    assert response.json()["total"] == 1


def test_authentication_permission_and_membership_are_required(
    saved_view_client: TestClient, headers: dict[str, str], database: FakeDatabase
) -> None:
    created = saved_view_client.post(ROUTE, headers=headers, json=BODY)
    assert created.status_code == 201
    view = created.json()["data"]
    path = f"{ROUTE}/{view['id']}"
    draft = {**BODY, "name": "Unauthorized change"}
    operations = (
        ("GET", ROUTE, {}),
        ("POST", ROUTE, {"json": draft}),
        ("PUT", path, {"json": draft}),
    )
    for method, url, kwargs in operations:
        response = saved_view_client.request(method, url, **kwargs)
        assert_error(response, 401, "unauthenticated", "Not authenticated")
    # The existing dynamic finding route still resolves alongside the static preference path.
    detail = saved_view_client.get(f"/api/v1/risks/{uuid4()}")
    assert_error(detail, 401, "unauthenticated", "Not authenticated")
    database.permissions.remove("documents.view")
    for method, url, kwargs in operations:
        response = saved_view_client.request(method, url, headers=headers, **kwargs)
        assert_error(response, 403, "forbidden", "Missing required permission 'documents.view'")
    database.permissions.append("documents.view")
    membership = database.membership
    database.membership = None  # A legacy profile organization is not proof of membership.
    for method, url, kwargs in operations:
        response = saved_view_client.request(method, url, headers=headers, **kwargs)
        assert_error(response, 403, "forbidden", "The user does not belong to an organization")
    database.membership = membership
    response = saved_view_client.get(ROUTE, headers=headers)
    assert response.status_code == 200
    assert response.json()["data"] == [view]
    assert response.json()["total"] == 1
