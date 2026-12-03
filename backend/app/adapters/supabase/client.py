"""PostgREST HTTP client.

The backend does **not** open a TCP connection to Postgres; it communicates
with Supabase over HTTP (ADR-04). Data access is therefore an HTTP request
with headers.

This module is the only place that decides which credentials accompany each
request, and that decision enforces isolation:

- `apikey`: the project's **public** key. PostgREST requires it to determine
  which schema to use.
- `Authorization`: the user's **JWT**, never the service key. With the user's
  JWT, RLS filters rows; with the service key, RLS does not apply and isolation
  would depend only on application code, exactly where it must not (`SKILL.md` 5.2).

The service key does not appear in this file or anywhere else in a user
request path; it is used only by the user-administration adapter (`SKILL.md` 9.2).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from app.domain.errors import (
    ConflictError,
    DomainError,
    DuplicateRoleError,
    ForbiddenError,
    InvalidConfigurationError,
    InvalidOperationError,
    NotFoundError,
    SessionNotRevocableError,
    SystemRoleError,
    UnauthenticatedError,
    UnexpectedError,
    ValidationError,
)

# SQLState code used by Postgres functions to reject an operation because the
# caller does not belong to the organization. PostgREST returns it in the error body.
CODIGO_SIN_PERMISO = "42501"

# SQLState code used by Postgres to reject a write that violates a unique index.
# PostgREST returns it with 409, which the use case expects for a duplicate
# (CE-08: two simultaneous uploads).
CODIGO_UNICIDAD = "23505"

# Codes used by role-catalog functions to reject an operation. Each maps to a
# domain error with its own status: the function reports what happened, and this
# adapter maps it to the API response.
CODIGO_ROL_DUPLICADO = "P0400"
CODIGO_ROL_DE_SISTEMA = "P0401"
CODIGO_PERMISO_DESCONOCIDO = "P0402"
CODIGO_SIN_PERMISO_CATALOGO = "P0403"
CODIGO_ROL_INEXISTENTE = "P0404"
CODIGO_ROL_EN_USO = "P0405"

# Codes used by model-configuration functions to reject an operation. Each maps
# to a domain error with its own status.
CODIGO_CONFIGURACION_INVALIDA = "P0500"
CODIGO_CONFIGURACION_PROHIBIDA = "P0501"
CODIGO_DOCUMENTO_SIN_PERMISO = "P0601"
CODIGO_DOCUMENTO_NO_ENCONTRADO = "P0600"

ERRORES_DE_FUNCION: dict[str, type[DomainError]] = {
    CODIGO_ROL_DUPLICADO: DuplicateRoleError,
    CODIGO_ROL_DE_SISTEMA: SystemRoleError,
    CODIGO_PERMISO_DESCONOCIDO: ValidationError,
    CODIGO_SIN_PERMISO_CATALOGO: ForbiddenError,
    CODIGO_ROL_INEXISTENTE: NotFoundError,
    CODIGO_ROL_EN_USO: ConflictError,
    CODIGO_CONFIGURACION_INVALIDA: InvalidConfigurationError,
    CODIGO_CONFIGURACION_PROHIBIDA: ForbiddenError,
    CODIGO_DOCUMENTO_SIN_PERMISO: ForbiddenError,
    CODIGO_DOCUMENTO_NO_ENCONTRADO: NotFoundError,
    "P0900": InvalidOperationError,
    "P0901": InvalidOperationError,
    "P0902": InvalidOperationError,
    "P0904": InvalidOperationError,
    "P0905": ForbiddenError,
}


def create_http_client(supabase_url: str, anon_key: str) -> httpx.AsyncClient:
    """Return the process-wide HTTP client and its connection pool.

    Create it once at startup and share it: a client per request would open a
    connection for every request and lose *keep-alive*.
    """
    return httpx.AsyncClient(
        base_url=f"{supabase_url.rstrip('/')}/rest/v1/",
        headers={"apikey": anon_key},
        timeout=httpx.Timeout(10.0, connect=5.0),
    )


@dataclass(frozen=True)
class DataClient:
    """Access data with the user's credentials propagated.

    This is immutable: `con_token` returns another view of the same pool with
    the user's JWT. Requests from the same user share connections, not credentials.
    """

    http: httpx.AsyncClient
    token: str | None = None

    def con_token(self, token: str) -> DataClient:
        """Return a view of the same client that carries the user's JWT."""
        return DataClient(http=self.http, token=token)

    async def seleccionar(
        self,
        tabla: str,
        columnas: str,
        filtros: dict[str, str],
        orden: str | None = None,
        limite: int | None = None,
        timeout: float | None = None,
    ) -> list[dict[str, Any]]:
        """Run a parameterized query. Return the rows or an empty list.

        Each filter is the **complete PostgREST expression** (`eq.<value>`,
        `gt.<value>`, ...): the operator is explicit so a filter with another
        operator does not become `eq.gt.<value>`.

        Values are sent as request **parameters**, not concatenated into the
        URL: `httpx` encodes them, and PostgREST treats them as data.

        `timeout` shortens the wait for **this** request. The readiness probe
        uses it because it must not wait indefinitely: a probe that takes as
        long as the database is unavailable is no longer a useful probe.
        """
        params: dict[str, str] = {"select": columnas}
        params.update(filtros)
        if orden is not None:
            params["order"] = orden
        if limite is not None:
            params["limit"] = str(limite)

        if timeout is None:
            response = await self.http.get(
                tabla,
                params=params,
                headers=self._request_headers(),
            )
        else:
            # In `httpx`, `timeout=None` means "no timeout," not "use the
            # default," so the no-timeout case has its own branch.
            response = await self.http.get(
                tabla,
                params=params,
                headers=self._request_headers(),
                timeout=timeout,
            )
        _raise_for_error_response(response)
        body = response.json()
        return list(body) if isinstance(body, list) else []

    async def seleccionar_paginado(
        self,
        tabla: str,
        columnas: str,
        filtros: dict[str, str],
        *,
        orden: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """Return one page of rows **and their total count**.

        A page of data alone is not enough: without the total, the UI cannot
        render pagination controls without a second request (`SKILL.md` 8).

        The total is sent in the `Content-Range` header (`0-19/47`), returned
        by PostgREST when using `Prefer: count=exact`.
        """
        params: dict[str, str] = {"select": columnas}
        params.update(filtros)
        if orden is not None:
            params["order"] = orden
        params["limit"] = str(size)
        params["offset"] = str((page - 1) * size)

        response = await self.http.get(
            tabla,
            params=params,
            headers={**self._request_headers(), "Prefer": "count=exact"},
        )
        if response.status_code == 416:
            # PostgREST returns 416 when the offset exceeds the total. The query
            # is valid: the page should be empty, not a server error.
            return [], _total_count(response)
        _raise_for_error_response(response)
        body = response.json()
        rows = list(body) if isinstance(body, list) else []
        return rows, _total_count(response)

    async def update(
        self,
        tabla: str,
        filtros: dict[str, str],
        cambios: dict[str, Any],
    ) -> int:
        """Run a parameterized update. Return the number of affected rows.

        Filters are the **complete PostgREST expression**, as in `seleccionar`,
        and changes are sent as body parameters.

        The RLS policy determines which rows the write can reach: the request
        carries the user's JWT, not the service key.

        `Prefer: count=exact` makes PostgREST report the affected row count in
        `Content-Range`. Without it, a `PATCH` affecting zero rows returns 204
        just like one that updates rows, and the use case cannot distinguish
        "written" from "not written".
        """
        response = await self.http.patch(
            tabla,
            params=filtros,
            json=cambios,
            headers={**self._request_headers(), "Prefer": "count=exact"},
        )
        _raise_for_error_response(response)
        return _affected_row_count(response)

    async def insertar(self, tabla: str, row: dict[str, Any]) -> None:
        """Perform a write. Return an error if the policy rejects it."""
        response = await self.http.post(
            tabla,
            json=row,
            headers={**self._request_headers(), "Prefer": "return=minimal"},
        )
        _raise_for_error_response(response)

    async def llamar_rpc(self, funcion: str, body: dict[str, Any]) -> Any:
        """Request an atomic operation from Postgres (ADR-04, `SKILL.md` 6.1)."""
        response = await self.http.post(
            f"rpc/{funcion}",
            json=body,
            headers=self._request_headers(),
        )
        _raise_for_error_response(response)
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    def _request_headers(self) -> dict[str, str]:
        """Build request headers; credentials are sent here and nowhere else."""
        if self.token is None:
            return {}
        return {"Authorization": f"Bearer {self.token}"}


def _error_body(response: httpx.Response) -> dict[str, Any]:
    """Return the PostgREST error body if it is JSON."""
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _total_count(response: httpx.Response) -> int:
    """Return the total row count from the `Content-Range` header.

    PostgREST returns `0-19/47` when there are 47 rows and 20 were requested.
    Without the header, the count is unknown, so return 0: "cannot be confirmed."
    """
    rango = response.headers.get("content-range", "")
    total = rango.rsplit("/", 1)[-1].strip()
    try:
        return int(total)
    except ValueError:
        return 0


def _affected_row_count(response: httpx.Response) -> int:
    """Return the number of rows affected by `PATCH` from `Content-Range`.

    PostgREST returns `0-0/1` when one row was affected and `*/0` when none
    were. Without the header, the count is unknown, so return 0: "cannot
    confirm that a write occurred."
    """
    rango = response.headers.get("content-range", "")
    total = rango.rsplit("/", 1)[-1].strip()
    try:
        return int(total)
    except ValueError:
        return 0


def _raise_for_error_response(response: httpx.Response) -> None:
    """Map a PostgREST error to the corresponding domain error.

    The database has already made the decision (through its policy or
    PostgreSQL function); this only maps the code. Preserve the original in
    `detalle` so debugging information is not lost.
    """
    if response.status_code < 400:
        return

    body = _error_body(response)
    codigo = str(body.get("code", ""))
    detail = str(body.get("message", response.text))[:500]

    error_de_funcion = ERRORES_DE_FUNCION.get(codigo)
    if error_de_funcion is not None:
        raise error_de_funcion(detail)

    if codigo == CODIGO_UNICIDAD or response.status_code == 409:
        # The unique index rejected the write: the resource's current state
        # conflicts with the operation. Return 409, not 500 (CE-08).
        raise ConflictError(detail)
    if codigo == CODIGO_SIN_PERMISO:
        raise SessionNotRevocableError(detail)
    if response.status_code == 401:
        raise UnauthenticatedError(detail)
    if response.status_code == 403:
        raise ForbiddenError(detail)
    if response.status_code == 404:
        raise NotFoundError(detail)
    raise UnexpectedError(detail=detail)
