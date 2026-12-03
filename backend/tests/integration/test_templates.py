"""Template management against local Supabase (HU-11, T6).

These tests exercise HTTP, use cases, versioning RPCs, and real RLS policies.
The service key is only used to set up and clean up data.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration

ROUTE = "/api/v1/templates"
SCHEMA = {
    "type": "object",
    "properties": {"field": {"type": ["string", "null"]}},
    "required": [],
    "additionalProperties": False,
}


def _headers(user: IntegrationUser) -> dict[str, str]:
    """Build the authentication header for the test user."""
    return {"Authorization": f"Bearer {user.token}"}


def _payload(name: str = "Test template", **changes: Any) -> dict[str, Any]:
    """Build a valid template and apply the requested changes."""
    return {
        "name": name,
        "instruction": "Extract the fields present without inventing data.",
        "schema": SCHEMA,
        **changes,
    }


@pytest.fixture
def created_templates(admin: SupabaseAdmin) -> Iterator[Callable[[str], None]]:
    """Delete created templates before the user is cleaned up."""
    ids: list[str] = []

    def register(template_id: str) -> None:
        """Record the identifier for cleanup after the test."""
        ids.append(template_id)

    yield register

    for template_id in ids:
        admin.delete("extraction_templates", {"id": f"eq.{template_id}"})


def _create(
    client: TestClient,
    user: IntegrationUser,
    register: Callable[[str], None],
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a template and record its identifier for cleanup."""
    response = client.post(ROUTE, headers=_headers(user), json=payload or _payload())
    assert response.status_code == 201, response.text
    resource = dict(response.json()["data"])
    register(resource["template_id"])
    return resource


def test_create_ignores_client_version_active_flag_and_organization(
    client: TestClient,
    test_user: Callable[..., IntegrationUser],
    created_templates: Callable[[str], None],
) -> None:
    """The server determines the version, status, and organization on creation."""
    user = test_user(role="admin")
    payload = _payload(
        version=99,
        active=False,
        organization_id=str(uuid.uuid4()),
    )

    created = _create(client, user, created_templates, payload)

    assert created["version"] == 1
    assert created["active"] is True
    assert created["organization_id"] == user.organization_id
    assert created["is_system"] is False


def test_edit_creates_immutable_version_and_keeps_only_one_active(
    client: TestClient,
    test_user: Callable[..., IntegrationUser],
    admin: SupabaseAdmin,
    created_templates: Callable[[str], None],
) -> None:
    """Editing preserves the previous version and leaves only one active version."""
    user = test_user(role="admin")
    original = _create(client, user, created_templates)
    previous = admin.rows(
        "extraction_templates",
        {
            "id": f"eq.{original['template_id']}",
            "select": "version,active,instruction,schema",
        },
    )[0]

    response = client.put(
        f"{ROUTE}/{original['template_id']}",
        headers=_headers(user),
        json=_payload("Name that must be ignored", active=False),
    )

    assert response.status_code == 200, response.text
    versioned = response.json()["data"]
    created_templates(versioned["template_id"])
    assert versioned["version"] == 2
    assert versioned["name"] == original["name"]
    rows = admin.rows(
        "extraction_templates",
        {
            "organization_id": f"eq.{user.organization_id}",
            "name": f"eq.{original['name']}",
            "select": "version,active,instruction,schema",
        },
    )
    assert sorted(row["version"] for row in rows) == [1, 2]
    assert sum(row["active"] for row in rows) == 1
    row_v1 = next(row for row in rows if row["version"] == 1)
    assert row_v1 == {**previous, "active": False}


def test_schema_error_is_not_saved_and_identifies_construction(
    client: TestClient,
    test_user: Callable[..., IntegrationUser],
    admin: SupabaseAdmin,
) -> None:
    """An invalid schema returns an explanatory error without persisting the template."""
    user = test_user(role="admin")
    name = f"Invalid schema {uuid.uuid4().hex[:8]}"
    response = client.post(
        ROUTE,
        headers=_headers(user),
        json=_payload(name, schema={"type": "object", "oneOf": []}),
    )

    assert response.status_code == 422, response.text
    # The error envelope carries the explanation in `detail`.
    assert "oneOf" in response.json()["errors"][0]["detail"]
    assert (
        admin.rows(
            "extraction_templates",
            {
                "organization_id": f"eq.{user.organization_id}",
                "name": f"eq.{name}",
                "select": "id",
            },
        )
        == []
    )


def test_reserved_field_name_is_not_saved_and_explains_why(
    client: TestClient,
    test_user: Callable[..., IntegrationUser],
    admin: SupabaseAdmin,
) -> None:
    """A field the envelope already carries is rejected without persisting the template."""
    user = test_user(role="admin")
    name = f"Reserved field {uuid.uuid4().hex[:8]}"
    response = client.post(
        ROUTE,
        headers=_headers(user),
        json=_payload(
            name,
            schema={
                "type": "object",
                "properties": {"title": {"type": ["string", "null"]}},
                "required": [],
                "additionalProperties": False,
            },
        ),
    )

    assert response.status_code == 422, response.text
    detail = response.json()["errors"][0]["detail"]
    assert "`title`" in detail
    assert "already carries" in detail
    assert (
        admin.rows(
            "extraction_templates",
            {
                "organization_id": f"eq.{user.organization_id}",
                "name": f"eq.{name}",
                "select": "id",
            },
        )
        == []
    )


def test_user_without_permission_cannot_create_templates(
    client: TestClient,
    test_user: Callable[..., IntegrationUser],
    admin: SupabaseAdmin,
) -> None:
    """Missing permission prevents creating and persisting a template."""
    user = test_user(role="analyst")
    name = f"Without permission {uuid.uuid4().hex[:8]}"

    response = client.post(ROUTE, headers=_headers(user), json=_payload(name))

    assert response.status_code == 403, response.text
    assert (
        admin.rows(
            "extraction_templates",
            {
                "organization_id": f"eq.{user.organization_id}",
                "name": f"eq.{name}",
                "select": "id",
            },
        )
        == []
    )


def test_duplicate_name_in_organization_returns_409(
    client: TestClient,
    test_user: Callable[..., IntegrationUser],
    created_templates: Callable[[str], None],
) -> None:
    """A name already used in the organization produces a conflict."""
    user = test_user(role="admin")
    name = f"Duplicate name {uuid.uuid4().hex[:8]}"
    _create(client, user, created_templates, _payload(name))

    response = client.post(ROUTE, headers=_headers(user), json=_payload(name))

    assert response.status_code == 409, response.text
    assert response.json()["errors"][0]["code"] == "duplicate_template"


def test_template_from_another_organization_returns_404(
    client: TestClient,
    test_user: Callable[..., IntegrationUser],
    created_templates: Callable[[str], None],
) -> None:
    """A template from another organization is hidden with a 404 response."""
    owner = test_user(role="admin")
    foreign_user = test_user(role="admin")
    created = _create(client, owner, created_templates)

    response = client.get(
        f"{ROUTE}/{created['template_id']}",
        headers=_headers(foreign_user),
    )

    assert response.status_code == 404, response.text
    assert response.json()["errors"][0]["code"] == "not_found"


def test_system_template_cannot_be_edited(
    client: TestClient,
    test_user: Callable[..., IntegrationUser],
    admin: SupabaseAdmin,
) -> None:
    """System templates cannot be modified from within the organization."""
    user = test_user(role="admin")
    seed = admin.rows(
        "extraction_templates",
        {
            "organization_id": "is.null",
            "name": "eq.Generic v1",
            "select": "id",
        },
    )[0]

    response = client.put(
        f"{ROUTE}/{seed['id']}",
        headers=_headers(user),
        json=_payload(),
    )

    assert response.status_code == 403, response.text


def test_deactivating_version_makes_active_query_return_error(
    client: TestClient,
    test_user: Callable[..., IntegrationUser],
    created_templates: Callable[[str], None],
) -> None:
    """Deactiveting the version prevents querying a nonexistent active template."""
    user = test_user(role="admin")
    created = _create(client, user, created_templates)

    response = client.put(
        f"{ROUTE}/{created['template_id']}/versions/1/deactivate",
        headers=_headers(user),
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["active"] is False

    active = client.get(f"{ROUTE}/active", headers=_headers(user))
    assert active.status_code == 422, active.text
    assert active.json()["errors"][0]["code"] == "template_without_active_version"


def test_list_includes_active_seed_template(
    client: TestClient,
    test_user: Callable[..., IntegrationUser],
) -> None:
    """The list includes the active system seed template."""
    user = test_user(role="analyst")

    response = client.get(ROUTE, headers=_headers(user))

    assert response.status_code == 200, response.text
    seed = next(
        template
        for template in response.json()["data"]
        if template["name"] == "Generic v1" and template["is_system"]
    )
    assert seed["version"] == 1
    assert seed["active"] is True


def test_filter_options_exclude_templates_without_analysis(
    client: TestClient,
    test_user: Callable[..., IntegrationUser],
    created_templates: Callable[[str], None],
) -> None:
    """Filter options exclude templates not yet used in an analysis."""
    user = test_user(role="admin")
    created = _create(client, user, created_templates, _payload("Test filter"))

    response = client.get(f"{ROUTE}/filter-options", headers=_headers(user))

    assert response.status_code == 200, response.text
    assert all(item["template_id"] != created["template_id"] for item in response.json()["data"])
