"""Storage adapter for metadata and signed downloads."""

from __future__ import annotations

from typing import Any

import httpx

from app.domain.errors import (
    DomainError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)

BUCKET_DOCUMENTOS = "documents"


class ArchivoPrivadoSupabase:
    """Use the user's session and preserve RLS for every Storage operation."""

    def __init__(
        self,
        supabase_url: str,
        anon_key: str,
        token: str,
        url_public: str | None = None,
        transporte: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._storage_url = f"{supabase_url.rstrip('/')}/storage/v1/"
        # The browser receives the signed URL, so it must use the **public** URL:
        # `host.docker.internal` does not resolve in the browser from inside a
        # container, causing the request to fail with "Failed to fetch".
        self._storage_url_publica = f"{(url_public or supabase_url).rstrip('/')}/storage/v1/"
        self._cabeceras = {
            "apikey": anon_key,
            "Authorization": f"Bearer {token}",
        }
        # The transport can be injected (like the API HTTP client), allowing
        # tests to intercept Storage without opening a socket.
        self._transporte = transporte

    async def metadata(self, path: str) -> tuple[int, str]:
        """Return the object's actual metadata: size and content type.

        The object may not exist yet because the upload failed and the document
        was registered without a file (SP-04). This is a 404, not a service
        failure.
        """
        body = await self._pedir(
            "GET",
            f"object/info/{BUCKET_DOCUMENTOS}/{path}",
            sin_archivo="The file does not exist in Storage yet",
        )
        tipo = body.get("content_type", body.get("contentType"))
        size = body.get("size")
        if not isinstance(size, int) or not isinstance(tipo, str):
            raise ServiceUnavailableError("Storage returned incomplete metadata")
        return size, tipo

    async def download_url(self, path: str, expires_in: int) -> str:
        """Return the signed download URL with a TTL in seconds.

        If the object is not in Storage, return a 404 with the SP-08 message:
        the document has no archived file.
        """
        body = await self._pedir(
            "POST",
            f"object/sign/{BUCKET_DOCUMENTOS}/{path}",
            body={"expiresIn": expires_in},
            sin_archivo="This document has no archived file",
        )
        signed_url = body.get("signedURL")
        if not isinstance(signed_url, str):
            raise ServiceUnavailableError("Storage did not return a signed URL")
        url = httpx.URL(f"{self._storage_url_publica.rstrip('/')}{signed_url}")
        return str(url.copy_add_param("download", ""))

    async def delete(self, path: str) -> None:
        """Delete an object using the actor's JWT and Storage RLS."""
        await self._pedir(
            "DELETE",
            f"object/{BUCKET_DOCUMENTOS}",
            body={"prefixes": [path]},
        )

    async def _pedir(
        self,
        metodo: str,
        ruta: str,
        body: dict[str, Any] | None = None,
        sin_archivo: str = "The file does not exist in Storage",
    ) -> dict[str, Any]:
        """Send a Storage request and map its errors.

        Storage responds with **400** for most errors and puts the actual
        status in the body, in `statusCode`: both a missing object (404) and
        an insufficient token (403) arrive as 400. Without reading that
        field, both would be returned as 503 and the SP-08 404 would be lost.

        Each failure retains its semantics: 404 becomes `NotFoundError`, 401
        and 403 become `ForbiddenError`, and a 5xx or network failure becomes
        `ServiceUnavailableError`. A domain error is never wrapped in a
        generic error (`SKILL.md` 12.6).
        """
        try:
            async with httpx.AsyncClient(
                base_url=self._storage_url,
                timeout=15.0,
                transport=self._transporte,
            ) as cliente:
                response = await cliente.request(
                    metodo,
                    ruta,
                    json=body,
                    headers=self._cabeceras,
                )
        except httpx.HTTPError as error:
            raise ServiceUnavailableError("Storage did not respond") from error
        if response.status_code >= 400:
            raise _error_de_storage(response, sin_archivo)
        return _cuerpo(response)


def _cuerpo(response: httpx.Response) -> dict[str, Any]:
    """Return the Storage response body if it is JSON."""
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _estado_de_storage(response: httpx.Response) -> int:
    """Return the status Storage intends to convey.

    The HTTP status is 400 for most errors; the actual status is in the body,
    in `statusCode`.
    """
    body = _cuerpo(response)
    try:
        return int(body["statusCode"])
    except (KeyError, TypeError, ValueError):
        return response.status_code


def _error_de_storage(response: httpx.Response, sin_archivo: str) -> DomainError:
    """Return the domain error corresponding to the Storage failure."""
    status = _estado_de_storage(response)
    if status == 404:
        return NotFoundError(sin_archivo)
    if status in (401, 403):
        return ForbiddenError("The user token does not reach the private file")
    return ServiceUnavailableError("Storage is not available")
