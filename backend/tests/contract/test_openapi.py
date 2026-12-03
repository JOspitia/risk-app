"""The API's OpenAPI contract.

The `openapi.json` file in this directory is a **generated fixture**, not a
handwritten file. The source code is authoritative; the snapshot only detects
contract changes.

The frontend's `npm run api:types` consumes this file
(`openapi-typescript ../backend/tests/contract/openapi.json`).

To regenerate it intentionally:

    UPDATE_OPENAPI_SNAPSHOT=1 pytest tests/contract
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.main import create_app

pytestmark = pytest.mark.contract

SNAPSHOT_PATH = Path(__file__).parent / "openapi.json"
REGENERATE_VARIABLE = "UPDATE_OPENAPI_SNAPSHOT"


@pytest.fixture
def client() -> TestClient:
    """The real application; the contract does not depend on a database."""
    config = Config(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="pub",
        supabase_service_role_key="srv",
    )
    with TestClient(create_app(config=config)) as http_client:
        yield http_client


def _serialize(document: dict[str, object]) -> str:
    """Serialize the snapshot stably, independent of key order."""
    return json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def test_openapi_contract_has_not_changed(client: TestClient) -> None:
    """The API contract is stable (`CHECKLIST.md`, Gate 9)."""
    current = _serialize(client.get("/openapi.json").json())

    regenerate = os.environ.get(REGENERATE_VARIABLE) == "1"
    if regenerate or not SNAPSHOT_PATH.exists():
        SNAPSHOT_PATH.write_text(current, encoding="utf-8")

    expected = SNAPSHOT_PATH.read_text(encoding="utf-8")
    assert expected == current, (
        "The OpenAPI contract changed. If intentional, regenerate the "
        f"snapshot with {REGENERATE_VARIABLE}=1 and review the diff."
    )


def test_snapshot_declares_authentication_routes(client: TestClient) -> None:
    """The contract includes the routes required by the frontend."""
    routes = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/auth/me" in routes
    assert "/api/v1/auth/logout" in routes
    assert "/api/v1/auth/login" not in routes


def test_snapshot_describes_the_response_envelope(client: TestClient) -> None:
    """The response envelope is documented and shared by success and errors."""
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    assert "ApiResponse_ProfileResource_" in schemas
    envelope = schemas["ApiResponse_ProfileResource_"]
    assert set(envelope["properties"]) == {
        "success",
        "message",
        "data",
        "errors",
        "timestamp",
    }


def test_profile_resource_uses_english_contract_fields(client: TestClient) -> None:
    """Profile fields exposed by the API follow the English contract."""
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    profile = schemas["ProfileResource"]
    assert set(profile["properties"]) == {
        "id",
        "first_name",
        "last_name",
        "second_last_name",
        "display_name",
        "role",
        "organization_id",
        "must_change_password",
    }


def test_role_api_schemas_use_english_contract_fields(client: TestClient) -> None:
    """Role resources and requests expose English field names."""
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    assert set(schemas["RoleResource"]["properties"]) == {
        "key",
        "name",
        "description",
        "is_system",
        "permissions",
    }
    assert set(schemas["RoleCatalogResource"]["properties"]) == {
        "roles",
        "effective_permissions",
    }
    assert set(schemas["CreateRoleRequest"]["properties"]) == {
        "key",
        "name",
        "description",
        "permissions",
    }
    assert set(schemas["UpdateRoleRequest"]["properties"]) == {
        "name",
        "description",
        "permissions",
    }


def test_user_api_uses_english_paths_and_fields(client: TestClient) -> None:
    """User administration routes and schemas follow the English contract."""
    document = client.get("/openapi.json").json()
    paths = document["paths"]
    assert "/api/v1/users" in paths
    assert "/api/v1/users/{user_id}" in paths
    assert "/api/v1/users/{user_id}/credentials" in paths
    assert "/api/v1/usuarios" not in paths

    schemas = document["components"]["schemas"]
    assert set(schemas["UserResource"]["properties"]) == {
        "id",
        "first_name",
        "last_name",
        "second_last_name",
        "display_name",
        "email",
        "role",
        "organization_id",
        "must_change_password",
        "active",
    }
    assert set(schemas["CreateUserRequest"]["properties"]) == {
        "first_name",
        "last_name",
        "second_last_name",
        "email",
        "role",
        "organization_id",
    }
    assert set(schemas["UpdateUserRequest"]["properties"]) == {
        "role",
        "organization_id",
        "active",
    }


def test_business_routes_and_operation_ids_use_english(client: TestClient) -> None:
    """Business endpoints expose English route and operation names."""
    document = client.get("/openapi.json").json()
    paths = document["paths"]
    assert "/api/v1/documents" in paths
    assert "/api/v1/templates" in paths
    assert "/api/v1/jobs" in paths
    assert "/api/v1/risks" in paths
    assert "/api/v1/configuration/models" in paths
    assert "/api/v1/documentos" not in paths
    assert all(
        operation["operationId"].isascii()
        for path in paths.values()
        for operation in path.values()
        if isinstance(operation, dict) and "operationId" in operation
    )
