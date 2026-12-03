"""Storage adapter: each failure preserves its semantics (D4).

Storage responds with **400** for almost everything and puts the real status in
the response body, in `statusCode`. Without reading that field, both a missing
object (404) and an insufficient token (403) arrive as 400, and the adapter
cannot distinguish them: both are disguised as a 503.

| Failure | Domain error | Status |
|---|---|---|
| object does not exist | `NotFoundError` | 404 |
| token is insufficient (401 or 403) | `ForbiddenError` | 403 |
| 5xx or network failure | `ServiceUnavailableError` | 503 |
"""

from __future__ import annotations

import httpx
import pytest

from app.adapters.storage.supabase import SupabasePrivateFile
from app.domain.errors import (
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)

pytestmark = pytest.mark.unit

URL = "https://example.supabase.co"
PATH = "c41a0000-0000-4000-8000-000000000001/3ad2a179-04be-4023-86ff-9bfb0660adf7/x.pdf"


def _adapter(response: httpx.Response | Exception) -> SupabasePrivateFile:
    """The adapter with the transport intercepted: no network access."""
    if isinstance(response, Exception):

        def _fail(request: httpx.Request) -> httpx.Response:
            raise response

    else:

        def _fail(request: httpx.Request) -> httpx.Response:
            return response

    return SupabasePrivateFile(
        supabase_url=URL,
        anon_key="pub",
        token="the-jwt",
        transport=httpx.MockTransport(_fail),
    )


def _from_storage(status: int, message: str = "failure") -> httpx.Response:
    """The response returned by Storage: HTTP 400 with the real status in the body."""
    return httpx.Response(
        400,
        json={"statusCode": str(status), "error": "x", "message": message},
    )


class TestMetadata:
    """The object's actual metadata."""

    async def test_returns_size_and_content_type(self) -> None:
        adapter = _adapter(
            httpx.Response(200, json={"size": 256, "content_type": "application/pdf"}),
        )
        assert await adapter.metadata(PATH) == (256, "application/pdf")

    async def test_missing_object_returns_404(self) -> None:
        """The object may not exist: the upload failed (SP-04)."""
        adapter = _adapter(_from_storage(404, "Object not found"))
        with pytest.raises(NotFoundError) as exception:
            await adapter.metadata(PATH)
        assert exception.value.http_status == 404

    async def test_insufficient_token_permission_returns_403(self) -> None:
        adapter = _adapter(_from_storage(403, "Unauthorized"))
        with pytest.raises(ForbiddenError) as exception:
            await adapter.metadata(PATH)
        assert exception.value.http_status == 403

    async def test_server_error_returns_503(self) -> None:
        adapter = _adapter(httpx.Response(500, text="boom"))
        with pytest.raises(ServiceUnavailableError) as exception:
            await adapter.metadata(PATH)
        assert exception.value.http_status == 503

    async def test_network_failure_returns_503(self) -> None:
        adapter = _adapter(httpx.ConnectError("there is no network"))
        with pytest.raises(ServiceUnavailableError):
            await adapter.metadata(PATH)


class TestDownloadUrl:
    """The signed download URL."""

    async def test_returns_url_with_download_parameter(self) -> None:
        adapter = _adapter(
            httpx.Response(200, json={"signedURL": "/object/sign/documents/x.pdf?token=abc"}),
        )
        url = await adapter.download_url(PATH, 3600)
        assert url.startswith(f"{URL}/storage/v1/object/sign/documents/x.pdf")
        assert "download" in url

    async def test_signed_url_uses_public_address(self) -> None:
        """The URL is used by the browser, so it must be publicly reachable.

        Inside a container, `host.docker.internal` does not resolve in the
        browser, so the request fails with "Failed to fetch".
        """
        adapter = SupabasePrivateFile(
            supabase_url="http://host.docker.internal:54321",
            anon_key="pub",
            token="the-jwt",
            url_public="http://127.0.0.1:54321",
            transport=httpx.MockTransport(
                lambda _request: httpx.Response(
                    200,
                    json={"signedURL": "/object/sign/documents/x.pdf?token=abc"},
                )
            ),
        )
        url = await adapter.download_url(PATH, 3600)
        assert url.startswith("http://127.0.0.1:54321/storage/v1/object/sign/documents/x.pdf")
        assert "host.docker.internal" not in url

    async def test_missing_object_returns_404_with_sp08_message(self) -> None:
        """SP-08: the document has no archived file."""
        adapter = _adapter(_from_storage(404, "Object not found"))
        with pytest.raises(NotFoundError) as exception:
            await adapter.download_url(PATH, 3600)
        assert exception.value.http_status == 404
        assert exception.value.message == "This document has no archived file"

    async def test_insufficient_token_permission_returns_403(self) -> None:
        adapter = _adapter(_from_storage(401, "Invalid Compact JWS"))
        with pytest.raises(ForbiddenError) as exception:
            await adapter.download_url(PATH, 3600)
        assert exception.value.http_status == 403

    async def test_server_error_returns_503(self) -> None:
        adapter = _adapter(httpx.Response(502, text="bad gateway"))
        with pytest.raises(ServiceUnavailableError):
            await adapter.download_url(PATH, 3600)

    async def test_network_failure_returns_503(self) -> None:
        adapter = _adapter(httpx.ReadTimeout("too late"))
        with pytest.raises(ServiceUnavailableError):
            await adapter.download_url(PATH, 3600)


class TestDelete:
    """Deletion uses the objects endpoint with the actor's JWT."""

    async def test_sends_path_in_prefixes_and_preserves_jwt(self) -> None:
        requests: list[httpx.Request] = []

        def _capture(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, json={"message": "Successfully deleted"})

        adapter = SupabasePrivateFile(
            supabase_url=URL,
            anon_key="pub",
            token="the-jwt",
            transport=httpx.MockTransport(_capture),
        )

        await adapter.delete(PATH)

        assert requests[0].method == "DELETE"
        assert str(requests[0].url).endswith("/storage/v1/object/documents")
        assert requests[0].headers["authorization"] == "Bearer the-jwt"
        assert requests[0].headers["apikey"] == "pub"
        assert requests[0].read() == f'{{"prefixes":["{PATH}"]}}'.encode()

    async def test_missing_object_maps_to_404(self) -> None:
        adapter = _adapter(_from_storage(404, "Object not found"))

        with pytest.raises(NotFoundError):
            await adapter.delete(PATH)


class TestRequest:
    """The request to Storage carries the user's JWT."""

    async def test_credential_is_the_users_token(self) -> None:
        requests: list[httpx.Request] = []

        def _capture(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, json={"size": 1, "content_type": "application/pdf"})

        adapter = SupabasePrivateFile(
            supabase_url=URL,
            anon_key="pub",
            token="the-jwt",
            transport=httpx.MockTransport(_capture),
        )
        await adapter.metadata(PATH)

        assert requests[0].headers["authorization"] == "Bearer the-jwt"
        assert requests[0].headers["apikey"] == "pub"
