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
    ServiceUnavailableError,
    SessionNotRevocableError,
    UnauthenticatedError,
    UnexpectedError,
)

pytestmark = pytest.mark.unit

URL = "https://example.supabase.co/rest/v1/"
USER_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
SESSION_ID = "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd"


def _client(
    handler: Any,
    token: str | None = None,
) -> tuple[DataClient, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def _capture(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    http = httpx.AsyncClient(
        base_url=URL,
        headers={"apikey": "pub"},
        transport=httpx.MockTransport(_capture),
    )
    return DataClient(http=http, token=token), requests


class TestForwardedCredential:
    """Requests carry the user's JWT, never the service-role key."""

    async def test_credential_is_the_users_token(self) -> None:
        client, requests = _client(lambda _: httpx.Response(200, json=[]), token="the-jwt")
        await client.select("profiles", "id", {"id": "eq.1"})
        assert requests[0].headers["authorization"] == "Bearer the-jwt"

    async def test_public_key_is_always_forwarded(self) -> None:
        client, requests = _client(lambda _: httpx.Response(200, json=[]), token="the-jwt")
        await client.select("profiles", "id", {"id": "eq.1"})
        assert requests[0].headers["apikey"] == "pub"

    async def test_authorization_header_is_omitted_without_token(self) -> None:
        client, requests = _client(lambda _: httpx.Response(200, json=[]))
        await client.select("profiles", "id", {"id": "eq.1"})
        assert "authorization" not in requests[0].headers


class TestFilters:
    """The filter operator is explicit; `eq.` is not prepended."""

    async def test_filter_uses_the_provided_operator(self) -> None:
        client, requests = _client(lambda _: httpx.Response(200, json=[]))
        await client.select(
            "revoked_sessions",
            "session_id",
            {"session_id": "eq.abc", "expires_at": "gt.2026-11-27T12:00:00+00:00"},
        )
        url = str(requests[0].url)
        assert "session_id=eq.abc" in url
        assert "expires_at=gt.2026-11-27" in url
        assert "eq.gt." not in url

    async def test_values_are_url_encoded(self) -> None:
        """The value is a parameter, not text concatenated into the URL.

        The quote is URL-encoded, so it cannot terminate the filter value;
        this prevents filter injection.
        """
        client, requests = _client(lambda _: httpx.Response(200, json=[]))
        await client.select("profiles", "id", {"email": "eq.ana' OR '1'='1"})
        url = str(requests[0].url)
        assert "'" not in url
        assert "%27" in url


class TestPostgrestErrors:
    """Database error codes are mapped to domain errors."""

    async def test_42501_is_a_session_not_owned_by_user(self) -> None:
        client, _ = _client(
            lambda _: httpx.Response(
                403,
                json={"code": "42501", "message": "the session does not belong to the user"},
            ),
        )
        with pytest.raises(SessionNotRevocableError):
            await client.call_rpc("revoke_session", {"p_session_id": "x"})

    async def test_401_is_unauthenticated(self) -> None:
        client, _ = _client(lambda _: httpx.Response(401, json={"message": "invalid token"}))
        with pytest.raises(UnauthenticatedError):
            await client.select("profiles", "id", {"id": "eq.1"})

    async def test_403_is_forbidden(self) -> None:
        client, _ = _client(lambda _: httpx.Response(403, json={"message": "no permission"}))
        with pytest.raises(ForbiddenError):
            await client.select("profiles", "id", {"id": "eq.1"})

    async def test_404_is_not_found(self) -> None:
        client, _ = _client(lambda _: httpx.Response(404, json={"message": "does not exist"}))
        with pytest.raises(NotFoundError):
            await client.select("profiles", "id", {"id": "eq.1"})

    async def test_unknown_error_is_not_rewritten(self) -> None:
        """The original message is preserved in `detail` for debugging."""
        client, _ = _client(
            lambda _: httpx.Response(400, json={"code": "22007", "message": "invalid timestamp"}),
        )
        with pytest.raises(UnexpectedError) as exception:
            await client.select("profiles", "id", {"id": "eq.1"})
        assert "invalid timestamp" in (exception.value.detail or "")

    async def test_unique_constraint_409_is_a_conflict(self) -> None:
        """The unique index rejects the write with 409, not 500 (CE-08)."""
        client, _ = _client(
            lambda _: httpx.Response(
                409,
                json={
                    "code": "23505",
                    "message": (
                        'duplicate key value violates unique constraint "documents_hash_unique"'
                    ),
                },
            ),
        )
        with pytest.raises(ConflictError) as exception:
            await client.insert("documents", {"id": "1"})
        assert exception.value.http_status == 409

    async def test_409_without_unique_code_is_also_a_conflict(self) -> None:
        """A PostgREST 409 is a conflict, regardless of its error code."""
        client, _ = _client(lambda _: httpx.Response(409, json={"message": "conflict"}))
        with pytest.raises(ConflictError):
            await client.insert("documents", {"id": "1"})


class TestPageOutOfRange:
    """An offset beyond the total yields an empty page, not an API error."""

    async def test_pagination_416_returns_empty_page_and_total(self) -> None:
        client, _ = _client(
            lambda _: httpx.Response(
                416,
                json={"code": "PGRST103", "message": "Requested range not satisfiable"},
                headers={"Content-Range": "*/3"},
            ),
        )

        rows, total = await client.select_paginated(
            "documents",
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
        client, _ = _client(
            lambda _: httpx.Response(204, headers={"Content-Range": "0-0/1"}),
        )
        assert await client.update("documents", {"id": "eq.1"}, {"file_path": "x"}) == 1

    async def test_no_affected_rows_are_counted(self) -> None:
        """A `PATCH` affecting no rows still responds 204."""
        client, _ = _client(
            lambda _: httpx.Response(204, headers={"Content-Range": "*/0"}),
        )
        assert await client.update("documents", {"id": "eq.1"}, {"file_path": "x"}) == 0


class TestRevocation:
    """The revocation query, including its `expires_at` filter."""

    async def test_filters_by_session_and_expiration(self) -> None:
        client, requests = _client(lambda _: httpx.Response(200, json=[]), token="the-jwt")
        repository = RevokedSessionRepositorySupabase(client)
        await repository.is_revoked(SESSION_ID)
        url = str(requests[0].url)
        assert f"session_id=eq.{SESSION_ID}" in url
        assert "expires_at=gt." in url
        assert "limit=1" in url

    async def test_revoked_session_returns_true(self) -> None:
        client, _ = _client(
            lambda _: httpx.Response(
                200,
                json=[{"session_id": SESSION_ID, "user_id": str(USER_ID)}],
            ),
        )
        repository = RevokedSessionRepositorySupabase(client)
        assert await repository.is_revoked(SESSION_ID) is True

    async def test_active_session_returns_false(self) -> None:
        client, _ = _client(lambda _: httpx.Response(200, json=[]))
        repository = RevokedSessionRepositorySupabase(client)
        assert await repository.is_revoked(SESSION_ID) is False

    async def test_revocation_does_not_send_user_id(self) -> None:
        """The function obtains the user from `auth.uid()`; sending it would
        allow revoking another user's session."""
        client, requests = _client(lambda _: httpx.Response(204), token="the-jwt")
        repository = RevokedSessionRepositorySupabase(client)
        await repository.revoke(
            SESSION_ID,
            USER_ID,
            datetime.now(UTC) + timedelta(hours=1),
        )
        body = requests[0].content.decode("utf-8")
        assert "p_session_id" in body
        assert "user_id" not in body


class TestTransportFailures:
    """A database that does not answer is unavailable, not broken.

    The load measurement of the deployment gate returned one 500 under the
    expected load: the PostgREST connection timed out and the transport error
    escaped as an unexpected exception. The process did not fail, so the
    answer must be 503 (`ServiceUnavailableError`) and not 500.
    """

    async def test_timeout_becomes_service_unavailable(self) -> None:
        def _timeout(_: httpx.Request) -> httpx.Response:
            raise httpx.ConnectTimeout("the connection timed out")

        client, _ = _client(_timeout, token="the-jwt")
        with pytest.raises(ServiceUnavailableError):
            await client.select("documents", "id", {})

    async def test_refused_connection_becomes_service_unavailable(self) -> None:
        def _refused(_: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("the connection was refused")

        client, _ = _client(_refused, token="the-jwt")
        with pytest.raises(ServiceUnavailableError):
            await client.call_rpc("delete_document", {"p_document_id": "x"})

    async def test_read_timeout_becomes_service_unavailable(self) -> None:
        def _timeout(_: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("the answer did not arrive")

        client, _ = _client(_timeout, token="the-jwt")
        with pytest.raises(ServiceUnavailableError):
            await client.select_paginated("documents", "id", {})
