"""API envelope: one shape for success and error responses.

Every backend response has the same five fields: `success`, `message`, `data`,
`errors`, and `timestamp`. The client does not need to guess whether an error
is in `data` or `errors`, and an error **always** has a machine-readable
identifier (`code`), not just prose.

Timestamps are **RFC 3339** strings (`2026-11-27T12:00:00Z`), not decimal
epochs: JavaScript expects milliseconds while the API sends seconds, and the
client would render 1970 without reporting an error (`SKILL.md` 12.10 and 13.7).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, field_serializer


def timestamp() -> datetime:
    """Return the current instant in UTC with an explicit timezone."""
    return datetime.now(UTC)


class ErrorDetail(BaseModel):
    """An error in the response.

    `code` is the stable identifier used by the client to branch on (for
    example, `unauthenticated`); `detail` is the explanation for a person.
    """

    code: str
    detail: str


class ApiResponse[T](BaseModel):
    """The envelope, with the same shape for success and error responses."""

    success: bool
    message: str
    data: T | None = None
    errors: list[ErrorDetail] | None = None
    timestamp: datetime

    @classmethod
    def ok(cls, data: T, message: str = "OK") -> ApiResponse[T]:
        """Return a success response. `errors` is `null`, not an empty list."""
        return cls(
            success=True,
            message=message,
            data=data,
            errors=None,
            timestamp=timestamp(),
        )

    @classmethod
    def error(cls, message: str, code: str, detail: str | None = None) -> ApiResponse[Any]:
        """Return an error response. `data` is `null`, not an empty object."""
        return cls(
            success=False,
            message=message,
            data=None,
            errors=[ErrorDetail(code=code, detail=detail or message)],
            timestamp=timestamp(),
        )

    @field_serializer("timestamp", mode="plain", return_type=str)
    def _serialize_timestamp(self, value: datetime) -> str:
        """Serialize as RFC 3339 with `Z`, which `new Date(value)` parses unambiguously."""
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


class PaginatedApiResponse[T](ApiResponse[T]):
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
    def ok_paginated(
        cls,
        data: T,
        page: int,
        size: int,
        total: int,
        message: str = "OK",
    ) -> PaginatedApiResponse[T]:
        """Return a success response with pagination metadata."""
        total_pages = -(-total // size) if size > 0 else 0
        return cls(
            success=True,
            message=message,
            data=data,
            errors=None,
            timestamp=timestamp(),
            page=page,
            size=size,
            total=total,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_previous=page > 1,
        )
