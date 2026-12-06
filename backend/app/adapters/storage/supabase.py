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

DOCUMENTS_BUCKET = "documents"
RESPONSES_BUCKET = "responses"


class SupabasePrivateFile:
    """Use the user's session and preserve RLS for every Storage operation."""

    def __init__(
        self,
        supabase_url: str,
        anon_key: str,
        token: str,
        url_public: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        bucket: str = DOCUMENTS_BUCKET,
    ) -> None:
        self._storage_url = f"{supabase_url.rstrip('/')}/storage/v1/"
        # The browser receives the signed URL, so it must use the **public** URL:
        # `host.docker.internal` does not resolve in the browser from inside a
        # container, causing the request to fail with "Failed to fetch".
        self._storage_url_public = f"{(url_public or supabase_url).rstrip('/')}/storage/v1/"
        self._headers = {
            "apikey": anon_key,
            "Authorization": f"Bearer {token}",
        }
        # The bucket is a parameter because the project has two private buckets:
        # `documents` holds the archived reports and `responses` holds the PDF
        # responses of the findings and of the pentest (HU-13).
        self._bucket = bucket
        # The transport can be injected (like the API HTTP client), allowing
        # tests to intercept Storage without opening a socket.
        self._transport = transport

    async def metadata(self, path: str) -> tuple[int, str]:
        """Return the object's actual metadata: size and content type.

        The object may not exist yet because the upload failed and the document
        was registered without a file (SP-04). This is a 404, not a service
        failure.
        """
        body = await self._request(
            "GET",
            f"object/info/{self._bucket}/{path}",
            no_file="The file does not exist in Storage yet",
        )
        content_type = body.get("content_type", body.get("contentType"))
        size = body.get("size")
        if not isinstance(size, int) or not isinstance(content_type, str):
            raise ServiceUnavailableError("Storage returned incomplete metadata")
        return size, content_type

    async def download_url(self, path: str, expires_in: int) -> str:
        """Return the signed download URL with a TTL in seconds.

        If the object is not in Storage, return a 404 with the SP-08 message:
        the document has no archived file.
        """
        body = await self._request(
            "POST",
            f"object/sign/{self._bucket}/{path}",
            body={"expiresIn": expires_in},
            no_file="This document has no archived file",
        )
        signed_url = body.get("signedURL")
        if not isinstance(signed_url, str):
            raise ServiceUnavailableError("Storage did not return a signed URL")
        url = httpx.URL(f"{self._storage_url_public.rstrip('/')}{signed_url}")
        return str(url.copy_add_param("download", ""))

    async def delete(self, path: str) -> None:
        """Delete an object using the actor's JWT and Storage RLS."""
        await self._request(
            "DELETE",
            f"object/{self._bucket}",
            body={"prefixes": [path]},
        )

    async def _request(
        self,
        method: str,
        route: str,
        body: dict[str, Any] | None = None,
        no_file: str = "The file does not exist in Storage",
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
                transport=self._transport,
            ) as client:
                response = await client.request(
                    method,
                    route,
                    json=body,
                    headers=self._headers,
                )
        except httpx.HTTPError as error:
            raise ServiceUnavailableError("Storage did not respond") from error
        if response.status_code >= 400:
            raise _storage_error(response, no_file)
        return _body(response)


def _body(response: httpx.Response) -> dict[str, Any]:
    """Return the Storage response body if it is JSON."""
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _storage_status(response: httpx.Response) -> int:
    """Return the status Storage intends to convey.

    The HTTP status is 400 for most errors; the actual status is in the body,
    in `statusCode`.
    """
    body = _body(response)
    # The parentheses are kept with a formatter skip: the project targets
    # Python 3.14, where PEP 758 allows dropping them, but keeping them lets
    # the file parse on the older interpreters some tooling still uses.
    try:
        return int(body["statusCode"])
    except (KeyError, TypeError, ValueError):  # fmt: skip
        return response.status_code


def _storage_error(response: httpx.Response, no_file: str) -> DomainError:
    """Return the domain error corresponding to the Storage failure."""
    status = _storage_status(response)
    if status == 404:
        return NotFoundError(no_file)
    if status in (401, 403):
        return ForbiddenError("The user token does not reach the private file")
    return ServiceUnavailableError("Storage is not available")
