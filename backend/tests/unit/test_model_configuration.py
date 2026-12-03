"""Tests for AI engine configuration (HU-04).

One test per acceptance criterion and one per error path. When a criterion
and an error path describe **the same behavior**, one test covers both, as
shown here:

| Test | Covers |
|---|---|
| `test_missing_configuration_returns_defaults` | CA-08, SP-07 |
| `test_user_configuration_overrides_organization_configuration` | CA-01 |
| `test_chunk_size_is_derived_not_supplied_by_client` | CA-02 |
| `test_context_window_incompatible_with_model_returns_422` | CA-02, SP-06 |
| `test_missing_model_returns_422_without_saving` | CA-03, SP-02 |
| `test_deleting_personal_configuration_preserves_organization_configuration` | CA-04 |
| `test_organization_scope_requires_permission` | CA-05, SP-01 |
| `test_suggestion_is_not_saved_automatically` | CA-06 |
| `test_model_that_does_not_fit_device_is_saved` | CA-07, SP-03 |
| `test_saved_configuration_applies_without_restart` | CA-09 |
| `test_organization_change_is_audited` | CA-10 |
| `test_server_mode_does_not_exist` | CA-11 |
| `test_temperature_out_of_range_returns_422` | SP-04 |
| `test_overlap_larger_than_chunk_returns_422` | SP-05 |
| `test_retired_model_remains_readable_but_cannot_be_saved` | SP-08 |
| `test_active_context_organization_is_used` | SP-09 |

The database is fake, but it is **not a repository mock**: it mocks the HTTP
transport. The repository, row mapping, and queries run for real against the
rows returned by the fake database.

The **browser-side** paths are tested in the frontend: detecting device
capability (WebGPU) and displaying the specific warning are unrelated to the
backend.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from .conftest import (
    ORGANIZATION_ID,
    TEST_MEMBERSHIP,
    TEST_PROFILE,
    USER_ID,
)

pytestmark = pytest.mark.unit

# The other recommended model for structured extraction.
LIGHT_MODEL = "Llama-3.2-3B-Instruct-q4f16_1-MLC"
STRONG_MODEL = "Phi-4-mini-instruct-q4f16_1-MLC"
# The heaviest model in the catalog: estimated 3400 MB of VRAM.
HEAVY_MODEL = "Qwen3-4B-q4f16_1-MLC"
# A model no longer in the catalog: it was removed in a newer version.
RETIRED_MODEL = "retired-model-q4f16_1-MLC"

OTHER_ORGANIZATION_ID = "c41a0000-0000-4000-8000-000000000002"


def _row(
    *,
    scope: str = "user",
    model: str = LIGHT_MODEL,
    user_id: str | None = None,
    organization_id: str | None = None,
    chunk_size_pages: int = 3,
    overlap_pages: int = 1,
    context_window: int = 4096,
    temperature: float = 0.1,
) -> dict[str, Any]:
    """A `model_configurations` row as returned by the database."""
    return {
        "user_id": user_id if scope == "user" else None,
        "organization_id": organization_id if scope == "organization" else None,
        "scope": scope,
        "model": model,
        "execution_mode": "browser_local",
        "chunk_size_pages": chunk_size_pages,
        "overlap_pages": overlap_pages,
        "context_window": context_window,
        "temperature": temperature,
    }


def _body(**changes: Any) -> dict[str, Any]:
    """A save request body with the fields expected by the use case."""
    body: dict[str, Any] = {
        "scope": "user",
        "model": LIGHT_MODEL,
        "execution_mode": "browser_local",
        "context_window": 4096,
        "overlap_pages": 1,
        "temperature": 0.1,
    }
    body.update(changes)
    return body


def _save(client: TestClient, token: str, **changes: Any) -> Any:
    """A configuration `PUT` request."""
    return client.put(
        "/api/v1/configuration/model",
        json=_body(**changes),
        headers={"Authorization": f"Bearer {token}"},
    )


def _query(
    client: TestClient,
    token: str,
    scope: str | None = None,
) -> Any:
    """A `GET` request for the effective configuration or a specific scope."""
    params = {} if scope is None else {"scope": scope}
    return client.get(
        "/api/v1/configuration/model",
        params=params,
        headers={"Authorization": f"Bearer {token}"},
    )


class TestEffectiveConfiguration:
    """CA-01, CA-08, SP-07: what is returned and where it comes from."""

    def test_missing_configuration_returns_defaults(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """CA-08 and SP-07: defaults with `model_source = default`."""
        token = test_token()
        response = _query(client, token)

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["model"] == STRONG_MODEL
        assert data["model_source"] == "default"
        assert data["execution_mode"] == "browser_local"
        assert data["context_window"] == 4096
        assert data["chunk_size_pages"] == 3
        assert data["chunk_size_pages_derived"] is True
        assert data["overlap_pages"] == 1
        assert data["temperature"] == 0.10
        assert database.configurations == []

    def test_user_configuration_overrides_organization_configuration(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """CA-01: the user configuration takes precedence, and the response
        identifies its source."""
        database.configurations = [
            _row(
                scope="organization",
                model=STRONG_MODEL,
                organization_id=ORGANIZATION_ID,
            ),
            _row(scope="user", model=LIGHT_MODEL, user_id=USER_ID),
        ]

        response = _query(client, test_token())

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["model"] == LIGHT_MODEL
        assert data["model_source"] == "user"


class TestChunkSize:
    """CA-02: chunk size is calculated, not written by the client."""

    def test_chunk_size_is_derived_not_supplied_by_client(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """CA-02: the client-provided value is ignored (CE-01)."""
        response = _save(
            client,
            test_token(),
            chunk_size_pages=10,
        )

        assert response.status_code == 200
        assert response.json()["data"]["chunk_size_pages"] == 3
        saved = database.configurations[0]
        assert saved["chunk_size_pages"] == 3

    def test_context_window_incompatible_with_model_returns_422(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """CA-02 and SP-06: the context window cannot exceed the model's limit."""
        response = _save(client, test_token(), context_window=200_000)

        assert response.status_code == 422
        assert response.json()["errors"][0]["code"] == "invalid_context_window"
        assert database.configuration_saves == []


class TestSaveValidation:
    """CA-03, SP-02, SP-04, SP-05, and CA-11: values that are not saved."""

    def test_missing_model_returns_422_without_saving(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """CA-03 and SP-02: the model is validated against the closed list."""
        response = _save(client, test_token(), model="../../etc/passwd")

        assert response.status_code == 422
        assert response.json()["errors"][0]["code"] == "unknown_model"
        assert database.configuration_saves == []

    def test_temperature_out_of_range_returns_422(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """SP-04: temperature is outside the allowed range."""
        response = _save(client, test_token(), temperature=1.5)

        assert response.status_code == 422
        assert response.json()["errors"][0]["code"] == "temperature_out_of_range"
        assert database.configuration_saves == []

    def test_overlap_larger_than_chunk_returns_422(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """SP-05: overlap must be smaller than the derived chunk size."""
        response = _save(client, test_token(), overlap_pages=3)

        assert response.status_code == 422
        assert response.json()["errors"][0]["code"] == "invalid_overlap"
        assert database.configuration_saves == []

    def test_server_mode_does_not_exist(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """CA-11: `server_python` does not describe a real v1 mode."""
        response = _save(client, test_token(), execution_mode="server_python")

        assert response.status_code == 422
        assert response.json()["errors"][0]["code"] == "invalid_execution_mode"
        assert database.configuration_saves == []


class TestOrganizationScope:
    """CA-04, CA-05, SP-01, and SP-09: who can change what."""

    def test_organization_scope_requires_permission(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """CA-05 and SP-01: without `model_configuration.edit`, return 403 and change nothing."""
        database.permissions = [
            permission
            for permission in database.permissions
            if permission != "model_configuration.edit"
        ]
        database.configurations = [_row(scope="user", model=LIGHT_MODEL, user_id=USER_ID)]

        response = _save(
            client,
            test_token(),
            scope="organization",
            model=HEAVY_MODEL,
        )

        assert response.status_code == 403
        assert response.json()["errors"][0]["code"] == "forbidden"
        assert database.configuration_saves == []
        # Personal configuration is unaffected.
        assert database.configurations[0]["model"] == LIGHT_MODEL

    def test_deleting_personal_configuration_preserves_organization_configuration(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """CA-04: deleting the user setting makes the organization setting effective again."""
        database.configurations = [
            _row(
                scope="organization",
                model=STRONG_MODEL,
                organization_id=ORGANIZATION_ID,
            )
        ]
        token = test_token()
        assert _save(client, token).status_code == 200

        deletion = client.delete(
            "/api/v1/configuration/model",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert deletion.status_code == 200
        assert deletion.json()["data"]["model"] == STRONG_MODEL
        assert deletion.json()["data"]["model_source"] == "organization"

        query = _query(client, token)
        assert query.json()["data"]["model"] == STRONG_MODEL
        assert query.json()["data"]["model_source"] == "organization"

    def test_active_context_organization_is_used(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """SP-09: the active context's organization takes precedence."""
        # The effective organization comes from **membership** (ADR-33): the
        # audit context carries it, and it determines the scope.
        database.membership = {
            **TEST_MEMBERSHIP,
            "organization_id": OTHER_ORGANIZATION_ID,
        }
        database.profile = {**TEST_PROFILE, "organization_id": OTHER_ORGANIZATION_ID}
        database.configurations = [
            _row(
                scope="organization",
                model=STRONG_MODEL,
                organization_id=ORGANIZATION_ID,
            ),
            _row(
                scope="organization",
                model=LIGHT_MODEL,
                organization_id=OTHER_ORGANIZATION_ID,
            ),
        ]

        response = _query(client, test_token())

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["model"] == LIGHT_MODEL
        assert data["model_source"] == "organization"


class TestSuggestionAndDevice:
    """CA-06, CA-07, and SP-03: model suggestions and device capability."""

    def test_suggestion_is_not_saved_automatically(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """CA-06: the system suggests a model but does not save it automatically."""
        response = _query(client, test_token())

        assert response.status_code == 200
        data = response.json()["data"]
        assert data["suggested_model"] != ""
        # Querying does not write: the user confirms the suggestion.
        assert database.configuration_saves == []
        assert database.configurations == []

    def test_model_that_does_not_fit_device_is_saved(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """CA-07 and SP-03: device VRAM is a suggestion, not an error.

        Capability detection is approximate and runs in the browser: the
        backend cannot refuse to save a model because the device cannot run it.
        The interface displays the warning and estimate.
        """
        response = _save(client, test_token(), model=HEAVY_MODEL)

        assert response.status_code == 200
        assert response.json()["data"]["model"] == HEAVY_MODEL
        assert database.configurations[0]["model"] == HEAVY_MODEL


class TestSavedConfigurationAndAudit:
    """CA-09 and CA-10: changes apply without restarting and are audited."""

    def test_saved_configuration_applies_without_restart(
        self,
        client: TestClient,
        test_token: Any,
    ) -> None:
        """CA-09: the next read returns the updated values."""
        token = test_token()
        assert _save(client, token, model=HEAVY_MODEL, temperature=0.2).status_code == 200

        data = _query(client, token).json()["data"]

        assert data["model"] == HEAVY_MODEL
        assert data["temperature"] == 0.2
        assert data["model_source"] == "user"

    def test_organization_change_is_audited(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """CA-10: record the parameter, previous value, new value, and actor."""
        database.configurations = [
            _row(
                scope="organization",
                model=STRONG_MODEL,
                organization_id=ORGANIZATION_ID,
            )
        ]

        response = _save(
            client,
            test_token(),
            scope="organization",
            model=LIGHT_MODEL,
        )

        assert response.status_code == 200
        assert len(database.audit) == 1
        event = database.audit[0]
        assert event["action"] == "model_configuration.saved"
        assert event["user_id"] == USER_ID
        assert event["organization_id"] == ORGANIZATION_ID
        assert event["details"]["scope"] == "organization"
        changes = {change["parameter"]: change for change in event["details"]["parameters"]}
        assert changes["model"]["previous_value"] == STRONG_MODEL
        assert changes["model"]["new_value"] == LIGHT_MODEL


class TestRetiredModel:
    """SP-08: the retired model remains readable but cannot be saved again."""

    def test_retired_model_remains_readable_but_cannot_be_saved(
        self,
        client: TestClient,
        database: Any,
        test_token: Any,
    ) -> None:
        """SP-08: the saved configuration remains valid for reads."""
        database.configurations = [_row(scope="user", model=RETIRED_MODEL, user_id=USER_ID)]
        token = test_token()

        query = _query(client, token)

        assert query.status_code == 200
        assert query.json()["data"]["model"] == RETIRED_MODEL
        assert query.json()["data"]["model_available"] is False

        save = _save(client, token, model=RETIRED_MODEL)

        assert save.status_code == 422
        assert save.json()["errors"][0]["code"] == "unknown_model"
