"""Real Auth, PostgREST, and saved-view RLS against local synthetic fixtures."""

from __future__ import annotations

from collections.abc import Callable
from urllib.parse import urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Config

from .conftest import IntegrationUser, SupabaseAdmin, sign_in

pytestmark = pytest.mark.integration
ROUTE = "/api/v1/risks/saved-views"
TABLE = "saved_risk_views"
FILTERS = {"report_search": "Gateway", "finding_search": "TLS", "finding_status": "open"}
BODY = {"name": "Gateway review", "filters": FILTERS}


@pytest.fixture(autouse=True)
def require_loopback(local_config: Config) -> None:
    assert urlsplit(local_config.supabase_url).hostname in {"localhost", "127.0.0.1", "::1"}, (
        "Saved-view integration tests are restricted to loopback Supabase"
    )


def headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_view_survives_logout_and_only_explicit_update_changes_it(
    client: TestClient, test_user: Callable[..., IntegrationUser], local_config: Config
) -> None:
    owner = test_user()
    response = client.post(ROUTE, headers=headers(owner.token), json=BODY)
    assert response.status_code == 201
    view = response.json()["data"]
    assert view == {"id": view["id"], **BODY}
    draft = {"name": "Updated view", "filters": {**FILTERS, "finding_status": "closed"}}

    assert client.post("/api/v1/auth/logout", headers=headers(owner.token)).status_code == 200
    revoked = client.get(ROUTE, headers=headers(owner.token))
    assert revoked.status_code == 401
    new_token = sign_in(local_config.supabase_url, local_config.supabase_anon_key, owner.email)
    new_headers = headers(new_token)
    reopened = client.get(ROUTE, headers=new_headers)
    assert reopened.status_code == 200
    assert reopened.json()["data"] == [view]
    response = client.put(f"{ROUTE}/{view['id']}", headers=new_headers, json=draft)
    assert response.status_code == 200
    assert response.json()["data"] == {"id": view["id"], **draft}
    final = client.get(ROUTE, headers=new_headers)
    assert final.status_code == 200
    assert final.json()["data"] == [response.json()["data"]]
    assert final.json()["total"] == 1


def test_saved_views_are_private_even_for_admins_and_after_organization_change(
    client: TestClient,
    test_user: Callable[..., IntegrationUser],
    local_config: Config,
    admin: SupabaseAdmin,
) -> None:
    owner = test_user()
    peer = test_user(role="admin", organization_id=owner.organization_id)
    other = test_user()
    owner_headers = headers(owner.token)
    created = client.post(ROUTE, headers=owner_headers, json=BODY)
    assert created.status_code == 201
    view = created.json()["data"]
    update_path = f"{ROUTE}/{view['id']}"
    draft = {**BODY, "name": "Unauthorized change"}

    def assert_isolated(token: str) -> None:
        request_headers = headers(token)
        listing = client.get(ROUTE, headers=request_headers)
        assert listing.status_code == 200
        assert listing.json()["data"] == []
        assert listing.json()["total"] == 0
        rejected = client.put(update_path, headers=request_headers, json=draft)
        assert rejected.status_code == 404
        assert rejected.json()["errors"] == [
            {"code": "not_found", "detail": "Saved risk view not found"}
        ]
        # Target only the synthetic ID; test the policy independently of the API's scope filters.
        with httpx.Client(
            base_url=f"{local_config.supabase_url.rstrip('/')}/rest/v1/",
            headers={**request_headers, "apikey": local_config.supabase_anon_key},
        ) as data_api:
            params = {"id": f"eq.{view['id']}", "select": "id"}
            read = data_api.get(TABLE, params=params)
            assert read.status_code == 200
            assert read.json() == []
            patch = data_api.patch(
                TABLE,
                params=params,
                json={"name": draft["name"]},
                headers={"Prefer": "return=representation"},
            )
            assert patch.status_code == 200
            assert patch.json() == []

    assert_isolated(peer.token)
    assert_isolated(other.token)
    owner_filter = {"user_id": f"eq.{owner.id}"}
    membership = {"user_id": owner.id, "role": "analyst"}
    admin.delete("organization_members", owner_filter)
    try:
        admin.insert(
            "organization_members", {**membership, "organization_id": other.organization_id}
        )
        assert_isolated(owner.token)
    finally:
        admin.delete("organization_members", owner_filter)
        admin.insert(
            "organization_members", {**membership, "organization_id": owner.organization_id}
        )
    final = client.get(ROUTE, headers=owner_headers)
    assert final.status_code == 200
    assert final.json()["data"] == [view]
    assert final.json()["total"] == 1
