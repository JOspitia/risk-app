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

from app.adapters.storage.supabase import ArchivoPrivadoSupabase
from app.domain.errors import (
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)

pytestmark = pytest.mark.unit

URL = "https://ejemplo.supabase.co"
RUTA = "c41a0000-0000-4000-8000-000000000001/3ad2a179-04be-4023-86ff-9bfb0660adf7/x.pdf"


def _adaptador(response: httpx.Response | Exception) -> ArchivoPrivadoSupabase:
    """The adapter with the transport intercepted: no network access."""
    if isinstance(response, Exception):

        def _falla(peticion: httpx.Request) -> httpx.Response:
            raise response

    else:

        def _falla(peticion: httpx.Request) -> httpx.Response:
            return response

    return ArchivoPrivadoSupabase(
        supabase_url=URL,
        anon_key="pub",
        token="el-jwt",
        transporte=httpx.MockTransport(_falla),
    )


def _de_storage(status: int, message: str = "fallo") -> httpx.Response:
    """The response returned by Storage: HTTP 400 with the real status in the body."""
    return httpx.Response(
        400,
        json={"statusCode": str(status), "error": "x", "message": message},
    )


class TestMetadata:
    """The object's actual metadata."""

    async def test_returns_size_and_content_type(self) -> None:
        adaptador = _adaptador(
            httpx.Response(200, json={"size": 256, "content_type": "application/pdf"}),
        )
        assert await adaptador.metadata(RUTA) == (256, "application/pdf")

    async def test_missing_object_returns_404(self) -> None:
        """The object may not exist: the upload failed (SP-04)."""
        adaptador = _adaptador(_de_storage(404, "Object not found"))
        with pytest.raises(NotFoundError) as excepcion:
            await adaptador.metadata(RUTA)
        assert excepcion.value.http_status == 404

    async def test_insufficient_token_permission_returns_403(self) -> None:
        adaptador = _adaptador(_de_storage(403, "Unauthorized"))
        with pytest.raises(ForbiddenError) as excepcion:
            await adaptador.metadata(RUTA)
        assert excepcion.value.http_status == 403

    async def test_server_error_returns_503(self) -> None:
        adaptador = _adaptador(httpx.Response(500, text="boom"))
        with pytest.raises(ServiceUnavailableError) as excepcion:
            await adaptador.metadata(RUTA)
        assert excepcion.value.http_status == 503

    async def test_network_failure_returns_503(self) -> None:
        adaptador = _adaptador(httpx.ConnectError("no hay red"))
        with pytest.raises(ServiceUnavailableError):
            await adaptador.metadata(RUTA)


class TestDownloadUrl:
    """The signed download URL."""

    async def test_returns_url_with_download_parameter(self) -> None:
        adaptador = _adaptador(
            httpx.Response(200, json={"signedURL": "/object/sign/documentos/x.pdf?token=abc"}),
        )
        url = await adaptador.download_url(RUTA, 3600)
        assert url.startswith(f"{URL}/storage/v1/object/sign/documentos/x.pdf")
        assert "download" in url

    async def test_signed_url_uses_public_address(self) -> None:
        """The URL is used by the browser, so it must be publicly reachable.

        Inside a container, `host.docker.internal` does not resolve in the
        browser, so the request fails with "Failed to fetch".
        """
        adaptador = ArchivoPrivadoSupabase(
            supabase_url="http://host.docker.internal:54321",
            anon_key="pub",
            token="el-jwt",
            url_public="http://127.0.0.1:54321",
            transporte=httpx.MockTransport(
                lambda _peticion: httpx.Response(
                    200,
                    json={"signedURL": "/object/sign/documentos/x.pdf?token=abc"},
                )
            ),
        )
        url = await adaptador.download_url(RUTA, 3600)
        assert url.startswith("http://127.0.0.1:54321/storage/v1/object/sign/documentos/x.pdf")
        assert "host.docker.internal" not in url

    async def test_missing_object_returns_404_with_sp08_message(self) -> None:
        """SP-08: the document has no archived file."""
        adaptador = _adaptador(_de_storage(404, "Object not found"))
        with pytest.raises(NotFoundError) as excepcion:
            await adaptador.download_url(RUTA, 3600)
        assert excepcion.value.http_status == 404
        assert excepcion.value.message == "This document has no archived file"

    async def test_insufficient_token_permission_returns_403(self) -> None:
        adaptador = _adaptador(_de_storage(401, "Invalid Compact JWS"))
        with pytest.raises(ForbiddenError) as excepcion:
            await adaptador.download_url(RUTA, 3600)
        assert excepcion.value.http_status == 403

    async def test_server_error_returns_503(self) -> None:
        adaptador = _adaptador(httpx.Response(502, text="bad gateway"))
        with pytest.raises(ServiceUnavailableError):
            await adaptador.download_url(RUTA, 3600)

    async def test_network_failure_returns_503(self) -> None:
        adaptador = _adaptador(httpx.ReadTimeout("tarde demais"))
        with pytest.raises(ServiceUnavailableError):
            await adaptador.download_url(RUTA, 3600)


class TestDelete:
    """Deletion uses the objects endpoint with the actor's JWT."""

    async def test_sends_path_in_prefixes_and_preserves_jwt(self) -> None:
        peticiones: list[httpx.Request] = []

        def _capturar(peticion: httpx.Request) -> httpx.Response:
            peticiones.append(peticion)
            return httpx.Response(200, json={"message": "Successfully deleted"})

        adaptador = ArchivoPrivadoSupabase(
            supabase_url=URL,
            anon_key="pub",
            token="el-jwt",
            transporte=httpx.MockTransport(_capturar),
        )

        await adaptador.delete(RUTA)

        assert peticiones[0].method == "DELETE"
        assert str(peticiones[0].url).endswith("/storage/v1/object/documents")
        assert peticiones[0].headers["authorization"] == "Bearer el-jwt"
        assert peticiones[0].headers["apikey"] == "pub"
        assert peticiones[0].read() == f'{{"prefixes":["{RUTA}"]}}'.encode()

    async def test_missing_object_maps_to_404(self) -> None:
        adaptador = _adaptador(_de_storage(404, "Object not found"))

        with pytest.raises(NotFoundError):
            await adaptador.delete(RUTA)


class TestRequest:
    """The request to Storage carries the user's JWT."""

    async def test_credential_is_the_users_token(self) -> None:
        peticiones: list[httpx.Request] = []

        def _capturar(peticion: httpx.Request) -> httpx.Response:
            peticiones.append(peticion)
            return httpx.Response(200, json={"size": 1, "content_type": "application/pdf"})

        adaptador = ArchivoPrivadoSupabase(
            supabase_url=URL,
            anon_key="pub",
            token="el-jwt",
            transporte=httpx.MockTransport(_capturar),
        )
        await adaptador.metadata(RUTA)

        assert peticiones[0].headers["authorization"] == "Bearer el-jwt"
        assert peticiones[0].headers["apikey"] == "pub"
