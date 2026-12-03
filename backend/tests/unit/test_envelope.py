"""The API envelope, without a database or network.

The envelope has **the same shape** for success and errors, and timestamps are
RFC 3339 strings. These are the two things the frontend relies on to avoid
rendering 1970 or guessing where an error came from (`SKILL.md` 1.9 and 13.7).

The complete layer 7 test against real Supabase is in
`tests/integration/test_envelope.py`.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.adapters.http.error_handlers import register_handlers
from app.adapters.http.responses import ApiResponse, ErrorDetail, PaginatedApiResponse
from app.domain.errors import ConflictError, DuplicateDocumentError

pytestmark = pytest.mark.unit

ENVELOPE_FIELDS = {"success", "message", "data", "errors", "timestamp"}

# RFC 3339: a date, a `T`, a time, and an offset (`Z` or `+hh:mm`).
RFC_3339 = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$")


class TestSuccess:
    """A successful response."""

    def test_has_five_fields(self) -> None:
        envelope = ApiResponse.ok(data={"a": 1})
        assert set(envelope.model_dump()) == ENVELOPE_FIELDS

    def test_errors_are_null(self) -> None:
        envelope = ApiResponse.ok(data={"a": 1})
        assert envelope.errors is None
        assert envelope.success is True

    def test_default_message_is_ok(self) -> None:
        assert ApiResponse.ok(data=None).message == "OK"

    def test_empty_list_has_zero_pages(self) -> None:
        page = PaginatedApiResponse.ok_paginated(
            {"documents": []},
            page=1,
            size=20,
            total=0,
        )

        assert page.total_pages == 0
        assert page.has_next is False
        assert page.has_previous is False


class TestErrorResponse:
    """An error response: the same shape, with a readable code."""

    def test_has_five_fields(self) -> None:
        envelope = ApiResponse.error(message="Unauthenticated", code="unauthenticated")
        assert set(envelope.model_dump()) == ENVELOPE_FIELDS

    def test_data_is_null(self) -> None:
        envelope = ApiResponse.error(message="Unauthenticated", code="unauthenticated")
        assert envelope.data is None
        assert envelope.success is False

    def test_returns_machine_readable_code(self) -> None:
        envelope = ApiResponse.error(message="Unauthenticated", code="unauthenticated")
        assert envelope.errors == [
            ErrorDetail(code="unauthenticated", detail="Unauthenticated"),
        ]


class TestConflict:
    """A 409 uses the envelope, whether or not it references a document (D1)."""

    def test_conflict_without_existing_document_uses_envelope(self) -> None:
        """Any `ConflictError`: `data` is `null` and the code is readable."""
        app = FastAPI()
        register_handlers(app)

        @app.get("/collision")
        async def collision() -> None:
            raise ConflictError("The resource's current state conflicts with the operation")

        with TestClient(app) as client:
            response = client.get("/collision")

        assert response.status_code == 409
        body = response.json()
        assert set(body) == ENVELOPE_FIELDS
        assert body["success"] is False
        assert body["data"] is None
        assert body["errors"][0]["code"] == "conflict"

    def test_duplicate_includes_existing_document(self) -> None:
        """A duplicate is the only conflict that references a document."""
        app = FastAPI()
        register_handlers(app)

        @app.get("/duplicate")
        async def duplicate() -> None:
            raise DuplicateDocumentError("d81a0000-0000-4000-8000-000000000002")

        with TestClient(app) as client:
            response = client.get("/duplicate")

        assert response.status_code == 409
        body = response.json()
        assert body["data"] == {"existing_document_id": "d81a0000-0000-4000-8000-000000000002"}


class TestTimestamp:
    """The timestamp is an RFC 3339 string, not a decimal epoch."""

    def test_is_a_string(self) -> None:
        serialized = ApiResponse.ok(data=None).model_dump(mode="json")
        assert isinstance(serialized["timestamp"], str)

    def test_matches_rfc_3339(self) -> None:
        serialized = ApiResponse.ok(data=None).model_dump(mode="json")
        assert RFC_3339.match(serialized["timestamp"]), serialized["timestamp"]

    def test_is_not_a_decimal_epoch(self) -> None:
        serialized = ApiResponse.ok(data=None).model_dump(mode="json")
        assert not serialized["timestamp"].replace(".", "", 1).isdigit()

    def test_parses_to_the_correct_year(self) -> None:
        """What `new Date(value)` does in JavaScript."""
        serialized = ApiResponse.ok(data=None).model_dump(mode="json")
        instant = datetime.fromisoformat(serialized["timestamp"].replace("Z", "+00:00"))
        assert instant.year == datetime.now(UTC).year
        assert instant.tzinfo is not None

    def test_error_uses_the_same_series(self) -> None:
        serialized = ApiResponse.error(message="x", code="y").model_dump(mode="json")
        assert RFC_3339.match(serialized["timestamp"]), serialized["timestamp"]
