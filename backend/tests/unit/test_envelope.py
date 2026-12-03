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

from app.adapters.http.error_handlers import registrar_manejadores
from app.adapters.http.responses import DetalleError, Respuesta, RespuestaPaginada
from app.domain.errors import ConflictError, DuplicateDocumentError

pytestmark = pytest.mark.unit

CAMPOS_DEL_ENVELOPE = {"success", "message", "data", "errors", "timestamp"}

# RFC 3339: a date, a `T`, a time, and an offset (`Z` or `+hh:mm`).
RFC_3339 = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$")


class TestSuccess:
    """A successful response."""

    def test_has_five_fields(self) -> None:
        envelope = Respuesta.ok(data={"a": 1})
        assert set(envelope.model_dump()) == CAMPOS_DEL_ENVELOPE

    def test_errors_are_null(self) -> None:
        envelope = Respuesta.ok(data={"a": 1})
        assert envelope.errors is None
        assert envelope.success is True

    def test_default_message_is_ok(self) -> None:
        assert Respuesta.ok(data=None).message == "OK"

    def test_empty_list_has_zero_pages(self) -> None:
        page = RespuestaPaginada.ok_paginada(
            {"documentos": []},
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
        envelope = Respuesta.error(message="Unauthenticated", code="unauthenticated")
        assert set(envelope.model_dump()) == CAMPOS_DEL_ENVELOPE

    def test_data_is_null(self) -> None:
        envelope = Respuesta.error(message="Unauthenticated", code="unauthenticated")
        assert envelope.data is None
        assert envelope.success is False

    def test_returns_machine_readable_code(self) -> None:
        envelope = Respuesta.error(message="Unauthenticated", code="unauthenticated")
        assert envelope.errors == [
            DetalleError(code="unauthenticated", detalle="Unauthenticated"),
        ]


class TestConflict:
    """A 409 uses the envelope, whether or not it references a document (D1)."""

    def test_conflict_without_existing_document_uses_envelope(self) -> None:
        """Any `ConflictError`: `data` is `null` and the code is readable."""
        app = FastAPI()
        registrar_manejadores(app)

        @app.get("/choque")
        async def choque() -> None:
            raise ConflictError("The resource's current state conflicts with the operation")

        with TestClient(app) as cliente:
            response = cliente.get("/choque")

        assert response.status_code == 409
        cuerpo = response.json()
        assert set(cuerpo) == CAMPOS_DEL_ENVELOPE
        assert cuerpo["success"] is False
        assert cuerpo["data"] is None
        assert cuerpo["errors"][0]["codigo"] == "conflict"

    def test_duplicate_includes_existing_document(self) -> None:
        """A duplicate is the only conflict that references a document."""
        app = FastAPI()
        registrar_manejadores(app)

        @app.get("/duplicado")
        async def duplicado() -> None:
            raise DuplicateDocumentError("d81a0000-0000-4000-8000-000000000002")

        with TestClient(app) as cliente:
            response = cliente.get("/duplicado")

        assert response.status_code == 409
        cuerpo = response.json()
        assert cuerpo["data"] == {"documento_existente_id": "d81a0000-0000-4000-8000-000000000002"}


class TestTimestamp:
    """The timestamp is an RFC 3339 string, not a decimal epoch."""

    def test_is_a_string(self) -> None:
        serializado = Respuesta.ok(data=None).model_dump(mode="json")
        assert isinstance(serializado["timestamp"], str)

    def test_matches_rfc_3339(self) -> None:
        serializado = Respuesta.ok(data=None).model_dump(mode="json")
        assert RFC_3339.match(serializado["timestamp"]), serializado["timestamp"]

    def test_is_not_a_decimal_epoch(self) -> None:
        serializado = Respuesta.ok(data=None).model_dump(mode="json")
        assert not serializado["timestamp"].replace(".", "", 1).isdigit()

    def test_parses_to_the_correct_year(self) -> None:
        """What `new Date(value)` does in JavaScript."""
        serializado = Respuesta.ok(data=None).model_dump(mode="json")
        instante = datetime.fromisoformat(serializado["timestamp"].replace("Z", "+00:00"))
        assert instante.year == datetime.now(UTC).year
        assert instante.tzinfo is not None

    def test_error_uses_the_same_series(self) -> None:
        serializado = Respuesta.error(message="x", code="y").model_dump(mode="json")
        assert RFC_3339.match(serializado["timestamp"]), serializado["timestamp"]
