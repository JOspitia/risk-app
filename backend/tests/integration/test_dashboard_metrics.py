"""The metrics workspace counts the findings and keeps them isolated (ADR-88)."""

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
    target_date: str | None = None,
    decision: str | None = None,
    decision_at: str | None = None,
) -> str:
    document = admin.insert(
        "documents",
        {
            "user_id": user.id,
            "organization_id": user.organization_id,
            "file_name": "report-metrics.pdf",
            "sha256_hash": uuid.uuid4().hex * 2,
            "total_pages": 2,
            "size_bytes": 128,
            "mime_type": "application/pdf",
            "processing_mode": "browser_local",
            "status": "completed",
            "service": service,
            "service_version": "2",
            "evaluation_name": "Integration metrics",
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
            "data": {"code": "M.1", "service": service},
            "status": status,
            "target_date": target_date,
            "decision": decision,
            "decision_at": decision_at,
        },
    )
    return str(risk["id"])


def test_metrics_count_the_findings_by_status(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    analyst = test_user(role="analyst")
    _create_risk(admin, analyst, key="metric-open", status="open")
    _create_risk(admin, analyst, key="metric-closed", status="closed")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    response = client.post(
        "/api/v1/dashboard/metrics",
        headers=headers,
        json={"widgets": [{"metric": "open", "dimension": "status"}]},
    )

    assert response.status_code == 200, response.text
    payload = response.json()["data"]["widgets"][0]
    assert payload["total"] == 1
    assert payload["buckets"] == [{"bucket": "open", "count": 1}]
    assert payload["truncated"] is False


def test_metrics_group_the_findings_by_service(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    analyst = test_user(role="analyst")
    _create_risk(admin, analyst, key="metric-service-a", service="API")
    _create_risk(admin, analyst, key="metric-service-b", service="Web")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    response = client.post(
        "/api/v1/dashboard/metrics",
        headers=headers,
        json={"widgets": [{"metric": "open", "dimension": "service"}]},
    )

    assert response.status_code == 200, response.text
    payload = response.json()["data"]["widgets"][0]
    assert payload["total"] == 2
    assert sorted(bucket["bucket"] for bucket in payload["buckets"]) == ["API", "Web"]


def test_metrics_do_not_count_the_findings_of_another_organization(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    analyst = test_user(role="analyst")
    other = test_user(role="analyst")
    _create_risk(admin, analyst, key="metric-isolated")
    headers = {"Authorization": f"Bearer {other.token}"}

    response = client.post(
        "/api/v1/dashboard/metrics",
        headers=headers,
        json={"widgets": [{"metric": "open"}]},
    )

    assert response.status_code == 200, response.text
    assert response.json()["data"]["widgets"][0]["total"] == 0


def test_metrics_reject_an_unknown_metric(
    client: TestClient,
    test_user,
) -> None:
    analyst = test_user(role="analyst")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    response = client.post(
        "/api/v1/dashboard/metrics",
        headers=headers,
        json={"widgets": [{"metric": "invented"}]},
    )

    assert response.status_code == 400, response.text
    assert response.json()["errors"][0]["code"] == "validation_error"


def test_the_home_and_the_summary_screen_never_disagree(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """The widgets of the home count what the summary counts (ADR-88).

    The home shows the workspace and the summary screen shows the summary.
    The two calls implement the same rule, and this test pins that they
    answer the same numbers.
    """
    analyst = test_user(role="analyst")
    _create_risk(admin, analyst, key="agree-open")
    _create_risk(admin, analyst, key="agree-overdue", target_date="2020-01-01")
    followed = _create_risk(admin, analyst, key="agree-followed")
    admin.insert(
        "risk_history",
        {
            "risk_id": followed,
            "user_id": analyst.id,
            "user_name": "Integration owner",
            "type": "followup",
            "note": "Follow-up of the month",
        },
    )
    _create_risk(
        admin,
        analyst,
        key="agree-accepted",
        status="accepted",
        decision="acceptance",
        decision_at="2099-01-01",
    )
    _create_risk(
        admin,
        analyst,
        key="agree-expired",
        status="accepted",
        decision="acceptance",
        decision_at="2020-01-01",
    )
    _create_risk(admin, analyst, key="agree-closed", status="closed")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    summary = client.get("/api/v1/risks/summary", headers=headers)
    assert summary.status_code == 200, summary.text
    metrics = client.post(
        "/api/v1/dashboard/metrics",
        headers=headers,
        json={
            "widgets": [
                {"metric": "open"},
                {"metric": "overdue"},
                {"metric": "pending_follow_up"},
                {"metric": "acceptance"},
            ]
        },
    )
    assert metrics.status_code == 200, metrics.text

    answers = {
        widget["widget"]["metric"]: widget["total"] for widget in metrics.json()["data"]["widgets"]
    }
    data = summary.json()["data"]
    assert answers["open"] == data["open"]
    assert answers["overdue"] == data["overdue"]
    assert answers["pending_follow_up"] == data["pending_follow_ups"]
    assert answers["acceptance"] == data["current_acceptances"]


def test_layout_starts_with_the_default_and_keeps_the_choice_of_the_user(
    client: TestClient,
    test_user,
) -> None:
    analyst = test_user(role="analyst")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    default_layout = client.get("/api/v1/dashboard/layout", headers=headers)
    assert default_layout.status_code == 200, default_layout.text
    assert default_layout.json()["data"]["is_default"] is True
    widgets = default_layout.json()["data"]["widgets"]
    # The board opens with one chart over the whole width, and two at half (ADR-92).
    assert widgets[0]["visual"]["type"] == "area"
    assert widgets[0]["width"] == 4
    assert [widget["visual"]["type"] for widget in widgets[1:3]] == ["bar", "bar_horizontal"]
    assert all(widget["width"] == 2 for widget in widgets[1:3])
    # The default board shows every chart type of the catalog (ADR-91, ADR-92).
    assert {widget["visual"]["type"] for widget in widgets} == {
        "kpi",
        "bar",
        "bar_horizontal",
        "bar_stacked",
        "donut",
        "line",
        "area",
        "heatmap",
        "table",
    }

    saved = client.put(
        "/api/v1/dashboard/layout",
        headers=headers,
        json={
            "widgets": [
                {"metric": "open", "dimension": "service"},
                {"metric": "overdue", "scope": "mine", "period_days": 30},
            ]
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["data"]["is_default"] is False

    stored = client.get("/api/v1/dashboard/layout", headers=headers)
    assert stored.status_code == 200, stored.text
    widgets = stored.json()["data"]["widgets"]
    assert [widget["metric"] for widget in widgets] == ["open", "overdue"]
    assert widgets[0]["dimension"] == "service"
    assert widgets[1]["scope"] == "mine"
    assert widgets[1]["period_days"] == 30

    restored = client.post("/api/v1/dashboard/layout/reset", headers=headers)
    assert restored.status_code == 200, restored.text
    assert restored.json()["data"]["is_default"] is True
    assert len(restored.json()["data"]["widgets"]) == 12


def test_layout_is_not_shared_between_users(
    client: TestClient,
    test_user,
) -> None:
    first = test_user(role="analyst")
    second = test_user(role="analyst")

    client.put(
        "/api/v1/dashboard/layout",
        headers={"Authorization": f"Bearer {first.token}"},
        json={"widgets": [{"metric": "unassigned", "dimension": "assignee"}]},
    )

    response = client.get(
        "/api/v1/dashboard/layout",
        headers={"Authorization": f"Bearer {second.token}"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["data"]["is_default"] is True


def test_layout_rejects_more_widgets_than_the_limit(
    client: TestClient,
    test_user,
) -> None:
    analyst = test_user(role="analyst")
    headers = {"Authorization": f"Bearer {analyst.token}"}

    response = client.put(
        "/api/v1/dashboard/layout",
        headers=headers,
        json={"widgets": [{"metric": "open"} for _ in range(13)]},
    )

    assert response.status_code == 422, response.text
