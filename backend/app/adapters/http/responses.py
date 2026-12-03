"""API envelope: one shape for success and error responses.

Every backend response has the same five fields: `success`, `message`, `data`,
`errors`, and `timestamp`. The client does not need to guess whether an error
is in `data` or `errors`, and an error **always** has a machine-readable
identifier (`codigo`), not just prose.

Timestamps are **RFC 3339** strings (`2026-11-27T12:00:00Z`), not decimal
epochs: JavaScript expects milliseconds while the API sends seconds, and the
client would render 1970 without reporting an error (`SKILL.md` 12.10 and 13.7).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, field_serializer


def marca_de_tiempo() -> datetime:
    """Return the current instant in UTC with an explicit timezone."""
    return datetime.now(UTC)


class DetalleError(BaseModel):
    """An error in the response.

    `codigo` is the stable identifier used by the client to branch on (for
    example, `no_autenticado`); `detalle` is the explanation for a person.
    """

    codigo: str
    detail: str


class Respuesta[T](BaseModel):
    """The envelope, with the same shape for success and error responses."""

    success: bool
    message: str
    data: T | None = None
    errors: list[DetalleError] | None = None
    timestamp: datetime

    @classmethod
    def ok(cls, data: T, message: str = "OK") -> Respuesta[T]:
        """Return a success response. `errors` is `null`, not an empty list."""
        return cls(
            success=True,
            message=message,
            data=data,
            errors=None,
            timestamp=marca_de_tiempo(),
        )

    @classmethod
    def error(cls, message: str, codigo: str, detail: str | None = None) -> Respuesta[Any]:
        """Return an error response. `data` is `null`, not an empty object."""
        return cls(
            success=False,
            message=message,
            data=None,
            errors=[DetalleError(codigo=codigo, detail=detail or message)],
            timestamp=marca_de_tiempo(),
        )

    @field_serializer("timestamp", mode="plain", return_type=str)
    def _serializar_timestamp(self, value: datetime) -> str:
        """Serialize as RFC 3339 with `Z`, which `new Date(value)` parses unambiguously."""
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


class RespuestaPaginada[T](Respuesta[T]):
    """The envelope with **pagination metadata** (`SKILL.md` 8).

    Metadata is alongside `data`, not inside it: the client reads the same
    shape from every endpoint, while non-paginated endpoints omit these fields.
    """

    page: int
    size: int
    total: int
    total_pages: int = Field(serialization_alias="totalPages")
    has_next: bool = Field(serialization_alias="hasNext")
    has_previous: bool = Field(serialization_alias="hasPrevious")

    @classmethod
    def ok_paginada(
        cls,
        data: T,
        page: int,
        size: int,
        total: int,
        message: str = "OK",
    ) -> RespuestaPaginada[T]:
        """Return a success response with pagination metadata."""
        total_paginas = -(-total // size) if size > 0 else 0
        return cls(
            success=True,
            message=message,
            data=data,
            errors=None,
            timestamp=marca_de_tiempo(),
            page=page,
            size=size,
            total=total,
            total_pages=total_paginas,
            has_next=page < total_paginas,
            has_previous=page > 1,
        )
