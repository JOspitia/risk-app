"""Test model configuration against local Supabase.

Writes use PostgreSQL RPC functions (migration 016): they are `security
definer` and therefore check permissions in their own bodies. A repository
mock would test neither the ACL nor the per-scope unique index, so these tests
run against the real database.

The tests verify:

1. Saving twice does **not** leave two rows: the per-scope partial unique
   index makes the second write update the first (HU-04, section 6).
2. Organization scope requires `model_configuration.edit`, while personal scope
   does not (SP-01, assumption 7 of HU-04).
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration

RUTA_MOTOR = "/api/v1/configuration/model"

MODELO_A = "Llama-3.2-3B-Instruct-q4f16_1-MLC"
MODELO_B = "Phi-4-mini-instruct-q4f16_1-MLC"


def _autorizado(token: str) -> dict[str, str]:
    """Headers for an authenticated request."""
    return {"Authorization": f"Bearer {token}"}


def _cuerpo(model: str, scope: str = "user") -> dict[str, object]:
    """The request body for a save operation."""
    return {
        "scope": scope,
        "model": model,
        "execution_mode": "browser_local",
        "context_window": 4096,
        "overlap_pages": 1,
        "temperature": 0.1,
    }


def test_saving_twice_does_not_create_two_rows(
    client: TestClient,
    admin: SupabaseAdmin,
    test_user: Callable[..., IntegrationUser],
) -> None:
    """One personal configuration per user: the second save updates the first."""
    user = test_user(role="analyst")

    for model in (MODELO_A, MODELO_B):
        response = client.put(
            RUTA_MOTOR,
            json=_cuerpo(model),
            headers=_autorizado(user.token),
        )
        assert response.status_code == 200, response.text

    rows = admin.rows("model_configurations", {"user_id": f"eq.{user.id}"})
    assert len(rows) == 1
    assert rows[0]["model"] == MODELO_B
    assert rows[0]["chunk_size_pages"] == 3


def test_organization_scope_requires_permission(
    client: TestClient,
    test_user: Callable[..., IntegrationUser],
) -> None:
    """SP-01: the team policy requires `model_configuration.edit`."""
    # The `auditor` role has `model_configuration.view` but not `model_configuration.edit`.
    auditor = test_user(role="auditor")

    personal = client.put(
        RUTA_MOTOR,
        json=_cuerpo(MODELO_A),
        headers=_autorizado(auditor.token),
    )
    assert personal.status_code == 200, personal.text

    organization = client.put(
        RUTA_MOTOR,
        json=_cuerpo(MODELO_A, scope="organization"),
        headers=_autorizado(auditor.token),
    )
    assert organization.status_code == 403
    assert organization.json()["errors"][0]["codigo"] == "forbidden"
