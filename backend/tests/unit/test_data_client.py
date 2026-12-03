"""Tests for the PostgREST client.

The adapter is where the credential sent with each request is chosen, and
that choice upholds isolation. PostgREST filters are also especially prone to
silent breakage: an extra `eq.` turns `gt.` into `eq.gt.`, and the query stops
filtering as intended.

These tests intercept the HTTP transport; no network is used.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.sessions import RevokedSessionRepositorySupabase
from app.domain.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    SessionNotRevocableError,
    UnauthenticatedError,
    UnexpectedError,
)

pytestmark = pytest.mark.unit

URL = "https://ejemplo.supabase.co/rest/v1/"
USUARIO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
SESSION_ID = "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd"


def _cliente(
    manejador: Any,
    token: str | None = None,
) -> tuple[DataClient, list[httpx.Request]]:
    peticiones: list[httpx.Request] = []

    def _capturar(peticion: httpx.Request) -> httpx.Response:
        peticiones.append(peticion)
        return manejador(peticion)

    http = httpx.AsyncClient(
        base_url=URL,
        headers={"apikey": "pub"},
        transport=httpx.MockTransport(_capturar),
    )
    return DataClient(http=http, token=token), peticiones


class TestForwardedCredential:
    """Requests carry the user's JWT, never the service-role key."""

    async def test_credential_is_the_users_token(self) -> None:
        cliente, peticiones = _cliente(lambda _: httpx.Response(200, json=[]), token="el-jwt")
        await cliente.select("perfiles", "id", {"id": "eq.1"})
        assert peticiones[0].headers["authorization"] == "Bearer el-jwt"

    async def test_public_key_is_always_forwarded(self) -> None:
        cliente, peticiones = _cliente(lambda _: httpx.Response(200, json=[]), token="el-jwt")
        await cliente.select("perfiles", "id", {"id": "eq.1"})
        assert peticiones[0].headers["apikey"] == "pub"

    async def test_authorization_header_is_omitted_without_token(self) -> None:
        cliente, peticiones = _cliente(lambda _: httpx.Response(200, json=[]))
        await cliente.select("perfiles", "id", {"id": "eq.1"})
        assert "authorization" not in peticiones[0].headers


class TestFilters:
    """The filter operator is explicit; `eq.` is not prepended."""

    async def test_filter_uses_the_provided_operator(self) -> None:
        cliente, peticiones = _cliente(lambda _: httpx.Response(200, json=[]))
        await cliente.select(
            "sesiones_revocadas",
            "session_id",
            {"session_id": "eq.abc", "expira_en": "gt.2026-11-27T12:00:00+00:00"},
        )
        url = str(peticiones[0].url)
        assert "session_id=eq.abc" in url
        assert "expira_en=gt.2026-11-27" in url
        assert "eq.gt." not in url

    async def test_values_are_url_encoded(self) -> None:
        """The value is a parameter, not text concatenated into the URL.

        The quote is URL-encoded, so it cannot terminate the filter value;
        this prevents filter injection.
        """
        cliente, peticiones = _cliente(lambda _: httpx.Response(200, json=[]))
        await cliente.select("perfiles", "id", {"correo": "eq.ana' OR '1'='1"})
        url = str(peticiones[0].url)
        assert "'" not in url
        assert "%27" in url


class TestPostgrestErrors:
    """Database error codes are mapped to domain errors."""

    async def test_42501_is_a_session_not_owned_by_user(self) -> None:
        cliente, _ = _cliente(
            lambda _: httpx.Response(
                403,
                json={"code": "42501", "message": "la sesion no pertenece al usuario"},
            ),
        )
        with pytest.raises(SessionNotRevocableError):
            await cliente.call_rpc("revocar_sesion", {"p_session_id": "x"})

    async def test_401_is_unauthenticated(self) -> None:
        cliente, _ = _cliente(lambda _: httpx.Response(401, json={"message": "token invalido"}))
        with pytest.raises(UnauthenticatedError):
            await cliente.select("perfiles", "id", {"id": "eq.1"})

    async def test_403_is_forbidden(self) -> None:
        cliente, _ = _cliente(lambda _: httpx.Response(403, json={"message": "sin permiso"}))
        with pytest.raises(ForbiddenError):
            await cliente.select("perfiles", "id", {"id": "eq.1"})

    async def test_404_is_not_found(self) -> None:
        cliente, _ = _cliente(lambda _: httpx.Response(404, json={"message": "no existe"}))
        with pytest.raises(NotFoundError):
            await cliente.select("perfiles", "id", {"id": "eq.1"})

    async def test_unknown_error_is_not_rewritten(self) -> None:
        """The original message is preserved in `detail` for debugging."""
        cliente, _ = _cliente(
            lambda _: httpx.Response(400, json={"code": "22007", "message": "invalid timestamp"}),
        )
        with pytest.raises(UnexpectedError) as excepcion:
            await cliente.select("profiles", "id", {"id": "eq.1"})
        assert "invalid timestamp" in (excepcion.value.detail or "")

    async def test_unique_constraint_409_is_a_conflict(self) -> None:
        """The unique index rejects the write with 409, not 500 (CE-08)."""
        cliente, _ = _cliente(
            lambda _: httpx.Response(
                409,
                json={
                    "code": "23505",
                    "message": (
                        'duplicate key value violates unique constraint "documentos_hash_unico"'
                    ),
                },
            ),
        )
        with pytest.raises(ConflictError) as excepcion:
            await cliente.insert("documentos", {"id": "1"})
        assert excepcion.value.http_status == 409

    async def test_409_without_unique_code_is_also_a_conflict(self) -> None:
        """A PostgREST 409 is a conflict, regardless of its error code."""
        cliente, _ = _cliente(lambda _: httpx.Response(409, json={"message": "conflict"}))
        with pytest.raises(ConflictError):
            await cliente.insert("documentos", {"id": "1"})


class TestPageOutOfRange:
    """An offset beyond the total yields an empty page, not an API error."""

    async def test_pagination_416_returns_empty_page_and_total(self) -> None:
        cliente, _ = _cliente(
            lambda _: httpx.Response(
                416,
                json={"code": "PGRST103", "message": "Requested range not satisfiable"},
                headers={"Content-Range": "*/3"},
            ),
        )

        rows, total = await cliente.select_paginated(
            "documentos",
            "id",
            {},
            page=4,
            size=1,
        )

        assert rows == []
        assert total == 3


class TestAffectedRows:
    """`PATCH` reports how many rows it touched; otherwise the write is unknown."""

    async def test_one_affected_row_is_counted(self) -> None:
        cliente, _ = _cliente(
            lambda _: httpx.Response(204, headers={"Content-Range": "0-0/1"}),
        )
        assert await cliente.update("documentos", {"id": "eq.1"}, {"ruta": "x"}) == 1

    async def test_no_affected_rows_are_counted(self) -> None:
        """A `PATCH` affecting no rows still responds 204."""
        cliente, _ = _cliente(
            lambda _: httpx.Response(204, headers={"Content-Range": "*/0"}),
        )
        assert await cliente.update("documentos", {"id": "eq.1"}, {"ruta": "x"}) == 0


class TestRevocation:
    """The revocation query, including its `expira_en` filter."""

    async def test_filters_by_session_and_expiration(self) -> None:
        cliente, peticiones = _cliente(lambda _: httpx.Response(200, json=[]), token="el-jwt")
        repositorio = RevokedSessionRepositorySupabase(cliente)
        await repositorio.is_revoked(SESSION_ID)
        url = str(peticiones[0].url)
        assert f"session_id=eq.{SESSION_ID}" in url
        assert "expires_at=gt." in url
        assert "limit=1" in url

    async def test_revoked_session_returns_true(self) -> None:
        cliente, _ = _cliente(
            lambda _: httpx.Response(
                200,
                json=[{"session_id": SESSION_ID, "usuario_id": str(USUARIO_ID)}],
            ),
        )
        repositorio = RevokedSessionRepositorySupabase(cliente)
        assert await repositorio.is_revoked(SESSION_ID) is True

    async def test_active_session_returns_false(self) -> None:
        cliente, _ = _cliente(lambda _: httpx.Response(200, json=[]))
        repositorio = RevokedSessionRepositorySupabase(cliente)
        assert await repositorio.is_revoked(SESSION_ID) is False

    async def test_revocation_does_not_send_user_id(self) -> None:
        """The function obtains the user from `auth.uid()`; sending it would
        allow revoking another user's session."""
        cliente, peticiones = _cliente(lambda _: httpx.Response(204), token="el-jwt")
        repositorio = RevokedSessionRepositorySupabase(cliente)
        await repositorio.revoke(
            SESSION_ID,
            USUARIO_ID,
            datetime.now(UTC) + timedelta(hours=1),
        )
        cuerpo = peticiones[0].content.decode("utf-8")
        assert "p_session_id" in cuerpo
        assert "usuario_id" not in cuerpo
