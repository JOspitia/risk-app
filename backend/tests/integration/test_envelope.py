"""Layer 7 — Serialization contract against real Supabase.

The frontend integration depends on this, so it is tested **against the real
response body**, not the configuration (`SKILL.md` 13.7).

Assertions:

- Timestamps are RFC 3339 strings, not decimal epochs.
- `new Date(value)` in JavaScript returns the correct year.
- Booleans are `true`/`false`, not `0`/`1` or `"true"`.
- Nulls are explicit `null`: no missing keys or `"null"` strings.
- The envelope has the same shape for success and error responses.
- The error envelope includes a machine-readable identifier.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser

pytestmark = pytest.mark.integration

PROFILE_ROUTE = "/api/v1/auth/me"

CAMPOS_DEL_ENVELOPE = {"success", "message", "data", "errors", "timestamp"}

# RFC 3339: a date, a `T`, a time, and an offset (`Z` or `+hh:mm`).
RFC_3339 = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$",
)


class TestTimestamps:
    """The timestamp is a string in the format expected by JavaScript."""

    def test_timestamp_is_a_string(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        body = client.get(
            PROFILE_ROUTE,
            headers={"Authorization": f"Bearer {test_user().token}"},
        ).json()
        assert isinstance(body["timestamp"], str)

    def test_timestamp_matches_rfc_3339(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        body = client.get(
            PROFILE_ROUTE,
            headers={"Authorization": f"Bearer {test_user().token}"},
        ).json()
        assert RFC_3339.match(body["timestamp"]), body["timestamp"]

    def test_timestamp_is_not_a_decimal_epoch(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """A decimal epoch passes status checks but breaks the frontend."""
        body = client.get(
            PROFILE_ROUTE,
            headers={"Authorization": f"Bearer {test_user().token}"},
        ).json()
        assert not body["timestamp"].replace(".", "", 1).isdigit()

    def test_timestamp_parses_to_the_correct_year(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """Check the year returned by JavaScript's `new Date(value)`, not 1970."""
        body = client.get(
            PROFILE_ROUTE,
            headers={"Authorization": f"Bearer {test_user().token}"},
        ).json()
        instante = datetime.fromisoformat(body["timestamp"].replace("Z", "+00:00"))
        assert instante.year == datetime.now(UTC).year
        assert instante.tzinfo is not None

    def test_error_uses_the_same_timestamp_format(self, client: TestClient) -> None:
        body = client.get(PROFILE_ROUTE).json()
        assert RFC_3339.match(body["timestamp"]), body["timestamp"]


class TestEnvelopeShape:
    """The envelope has the same shape for success and error responses."""

    def test_success_has_all_five_fields(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        body = client.get(
            PROFILE_ROUTE,
            headers={"Authorization": f"Bearer {test_user().token}"},
        ).json()
        assert set(body) == CAMPOS_DEL_ENVELOPE

    def test_error_has_the_same_five_fields(self, client: TestClient) -> None:
        body = client.get(PROFILE_ROUTE).json()
        assert set(body) == CAMPOS_DEL_ENVELOPE

    def test_errors_are_null_on_success(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        body = client.get(
            PROFILE_ROUTE,
            headers={"Authorization": f"Bearer {test_user().token}"},
        ).json()
        assert body["errors"] is None
        assert body["success"] is True

    def test_data_is_null_on_error(self, client: TestClient) -> None:
        body = client.get(PROFILE_ROUTE).json()
        assert body["data"] is None
        assert body["success"] is False

    def test_error_contains_a_machine_readable_identifier(self, client: TestClient) -> None:
        body = client.get(PROFILE_ROUTE).json()
        assert isinstance(body["errors"], list)
        assert body["errors"][0]["codigo"] == "unauthenticated"
        assert body["errors"][0]["detalle"]


class TestTypes:
    """Check booleans, nulls, and identifiers in the real response body."""

    def test_booleans_are_json_booleans(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        body = client.get(
            PROFILE_ROUTE,
            headers={"Authorization": f"Bearer {test_user().token}"},
        ).json()
        assert body["data"]["must_change_password"] is False

    def test_nulls_are_explicit(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """`second_last_name` is `null`, not a missing key or the string `"null"`."""
        user = test_user(second_last_name=None)
        body = client.get(
            PROFILE_ROUTE,
            headers={"Authorization": f"Bearer {user.token}"},
        ).json()
        assert "second_last_name" in body["data"]
        assert body["data"]["second_last_name"] is None

    def test_identifiers_are_strings_without_precision_loss(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        user = test_user()
        body = client.get(
            PROFILE_ROUTE,
            headers={"Authorization": f"Bearer {user.token}"},
        ).json()
        assert isinstance(body["data"]["id"], str)
        assert body["data"]["id"] == user.id
