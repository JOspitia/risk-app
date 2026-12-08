"""The report template filters the counts and shows the rows behind them (ADR-90)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration


def _create_risk(
    admin: SupabaseAdmin,
    user: IntegrationUser,
    *,
    key: str,
    status: str = "open",
    service: str = "API",
    assignee: str | None = "Integration owner",
) -> str:
    document = admin.insert(
        "documents",
        {
            "user_id": user.id,
            "organization_id": user.organization_id,
            "file_name": "report-report.pdf",
            "sha256_hash": uuid.uuid4().hex * 2,
            "total_pages": 2,
            "size_bytes": 128,
            "mime_type": "application/pdf",
            "processing_mode": "browser_local",
            "status": "completed",
            "service": service,
            "service_version": "2",
            "evaluation_name": "Integration report",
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
            "evidence": {"pages": [1], "quote": "Evidence quote"},
            "data": {"code": "R.1", "severity": "High", "score": 7.5},
            "status": status,
            "assignee": assignee,
        },
    )
    return str(risk["id"])


def test_a_widget_filters_the_count(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    analyst = test_user(role="analyst")
    _create_risk(admin, analyst, key="filter-open", status="open")
    _create_risk(admin, analyst, key="filter-remediation", status="in_remediation")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    without_filters = client.post(
        "/api/v1/dashboard/metrics",
        headers=headers,
        json={"widgets": [{"metric": "open"}]},
    )
    assert without_filters.status_code == 200, without_filters.text
    # The metric "open" counts every finding that is not closed.
    assert without_filters.json()["data"]["widgets"][0]["total"] == 2

    with_filters = client.post(
        "/api/v1/dashboard/metrics",
        headers=headers,
        json={
            "widgets": [
                {
                    "metric": "open",
                    "filters": {"status": ["open"]},
                }
            ]
        },
    )
    assert with_filters.status_code == 200, with_filters.text
    # The filter of the widget is applied by the database, so only the
    # finding whose status is "open" is counted.
    assert with_filters.json()["data"]["widgets"][0]["total"] == 1
    assert with_filters.json()["data"]["widgets"][0]["buckets"] == [
        {"bucket": "total", "count": 1}
    ]


def test_a_widget_filters_by_service(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    analyst = test_user(role="analyst")
    _create_risk(admin, analyst, key="service-api", service="API")
    _create_risk(admin, analyst, key="service-web", service="Web")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    response = client.post(
        "/api/v1/dashboard/metrics",
        headers=headers,
        json={
            "widgets": [
                {
                    "metric": "open",
                    "dimension": "service",
                    "filters": {"service": ["Web"]},
                }
            ]
        },
    )

    assert response.status_code == 200, response.text
    payload = response.json()["data"]["widgets"][0]
    assert payload["total"] == 1
    assert payload["buckets"] == [{"bucket": "Web", "count": 1}]


def test_the_underlying_data_lists_the_rows_behind_a_number(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    analyst = test_user(role="analyst")
    risk_id = _create_risk(admin, analyst, key="underlying-open")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    response = client.post(
        "/api/v1/dashboard/widgets/data",
        headers=headers,
        json={"widget": {"metric": "open"}, "limit": 10},
    )

    assert response.status_code == 200, response.text
    rows = response.json()["data"]["rows"]
    assert len(rows) == 1
    assert rows[0]["id"] == risk_id
    assert rows[0]["key"] == "underlying-open"
    assert rows[0]["status"] == "open"
    assert rows[0]["service"] == "API"
    assert rows[0]["severity"] == "High"
    assert rows[0]["score"] == 7.5


def test_the_underlying_data_honors_the_filters(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    analyst = test_user(role="analyst")
    _create_risk(admin, analyst, key="rows-open", status="open")
    _create_risk(admin, analyst, key="rows-remediation", status="in_remediation")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    response = client.post(
        "/api/v1/dashboard/widgets/data",
        headers=headers,
        json={
            "widget": {"metric": "open", "filters": {"status": ["open"]}},
            "limit": 10,
        },
    )

    assert response.status_code == 200, response.text
    rows = response.json()["data"]["rows"]
    assert [row["key"] for row in rows] == ["rows-open"]


def test_the_underlying_data_of_a_group_lists_only_the_rows_of_that_group(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    analyst = test_user(role="analyst")
    _create_risk(admin, analyst, key="group-api", service="API")
    _create_risk(admin, analyst, key="group-web", service="Web")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    response = client.post(
        "/api/v1/dashboard/widgets/data",
        headers=headers,
        json={
            "widget": {"metric": "open", "dimension": "service"},
            "limit": 10,
            "bucket": "Web",
        },
    )

    assert response.status_code == 200, response.text
    rows = response.json()["data"]["rows"]
    # The drill-down of one group of the chart lists that group, and the group
    # is computed by the database with the expression the chart uses (ADR-93).
    assert [row["key"] for row in rows] == ["group-web"]

    every_row = client.post(
        "/api/v1/dashboard/widgets/data",
        headers=headers,
        json={"widget": {"metric": "open", "dimension": "service"}, "limit": 10},
    )
    assert every_row.status_code == 200, every_row.text
    assert [row["key"] for row in every_row.json()["data"]["rows"]] == [
        "group-api",
        "group-web",
    ]


def test_the_underlying_data_rejects_a_group_the_widget_cannot_produce(
    client: TestClient,
    test_user,
) -> None:
    analyst = test_user(role="analyst")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    response = client.post(
        "/api/v1/dashboard/widgets/data",
        headers=headers,
        json={"widget": {"metric": "open"}, "limit": 10, "bucket": "Web"},
    )

    # A domain rule that the request breaks answers 400 with its own code.
    assert response.status_code == 400, response.text
    assert response.json()["errors"][0]["code"] == "validation_error"


def test_the_layout_keeps_the_visual_and_the_filters(
    client: TestClient,
    test_user,
) -> None:
    analyst = test_user(role="analyst")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    saved = client.put(
        "/api/v1/dashboard/layout",
        headers=headers,
        json={
            "widgets": [
                {
                    "metric": "open",
                    "dimension": "status",
                    "visual": {
                        "type": "donut",
                        "palette": "category",
                        "title": "Open by status",
                        "show_title": True,
                        "background": "#101828",
                        "opacity": 90,
                        "border_color": "#344054",
                        "border_width": 2,
                        "border_sides": ["top"],
                        "border_radius": 2,
                        "title_color": "#ffffff",
                        "show_labels": True,
                    },
                    "filters": {"status": ["open"]},
                    "sort": "label_asc",
                    "width": 2,
                    "height": 2,
                }
            ]
        },
    )
    assert saved.status_code == 200, saved.text

    stored = client.get("/api/v1/dashboard/layout", headers=headers)
    assert stored.status_code == 200, stored.text
    widget = stored.json()["data"]["widgets"][0]
    assert widget["visual"]["type"] == "donut"
    assert widget["visual"]["palette"] == "category"
    assert widget["visual"]["title"] == "Open by status"
    assert widget["visual"]["background"] == "#101828"
    assert widget["visual"]["opacity"] == 90
    assert widget["visual"]["border_sides"] == ["top"]
    assert widget["visual"]["show_labels"] is True
    assert widget["filters"] == {"status": ["open"]}
    assert widget["sort"] == "label_asc"
    assert widget["width"] == 2
    assert widget["height"] == 2


def test_the_layout_rejects_a_widget_outside_the_contract(
    client: TestClient,
    test_user,
) -> None:
    analyst = test_user(role="analyst")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    response = client.put(
        "/api/v1/dashboard/layout",
        headers=headers,
        json={
            "widgets": [
                {
                    "metric": "open",
                    "visual": {"type": "spiral"},
                }
            ]
        },
    )

    assert response.status_code == 400, response.text
    assert response.json()["errors"][0]["code"] == "validation_error"


def test_the_layout_rejects_a_filter_of_an_unknown_field(
    client: TestClient,
    test_user,
) -> None:
    analyst = test_user(role="analyst")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    response = client.put(
        "/api/v1/dashboard/layout",
        headers=headers,
        json={
            "widgets": [
                {
                    "metric": "open",
                    "filters": {"invented": ["value"]},
                }
            ]
        },
    )

    assert response.status_code == 400, response.text


def test_the_rows_of_another_organization_are_not_listed(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    analyst = test_user(role="analyst")
    other = test_user(role="analyst")
    _create_risk(admin, analyst, key="isolated-rows")
    headers = {"Authorization": f"Bearer {other.token}"}

    response = client.post(
        "/api/v1/dashboard/widgets/data",
        headers=headers,
        json={"widget": {"metric": "open"}, "limit": 10},
    )

    assert response.status_code == 200, response.text
    assert response.json()["data"]["rows"] == []
