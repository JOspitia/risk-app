"""Output DTOs for job tracking.

The DTOs are **plain data**: they are not Pydantic models and do not know
about HTTP. The input adapter converts them into `JobResource`, which is the
API contract.

The persisted job row is a **storage detail**: it carries columns the API
never exposes (`user_id`, `type`, `last_heartbeat_at`). This module is the
boundary that keeps those columns out of the response: a use case returns a
`JobDTO`, never the row it read from the repository (Gate 4).

The DTO here is the tracked job of the analysis lifecycle. It is not the
`JobDTO` of the document use cases, which carries only the progress summary
shown inside a document.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class JobActivityDTO:
    """One activity recorded for a job."""

    report_id: str
    type: str
    message: str | None
    start_page: int | None
    end_page: int | None
    duration_ms: int | None
    created_at: datetime


@dataclass(frozen=True)
class JobDTO:
    """A tracked job as the API exposes it."""

    id: UUID
    document_id: UUID
    status: str
    progress: int
    mode: str
    created_at: datetime
    current_step: str | None = None
    file_name: str | None = None
    service: str | None = None
    service_version: str | None = None
    evaluation_name: str | None = None
    default_owner_name: str | None = None
    report_date: date | None = None
    due_date: date | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    duration_ms: int | None = None
    error_message: str | None = None
    activities: tuple[JobActivityDTO, ...] = ()
    retry_count: int = 0


def job_to_dto(row: Mapping[str, Any]) -> JobDTO:
    """Map a persisted job row to the output DTO.

    Only the columns the API declares are read. The columns that exist for the
    database alone (`user_id`, `type`, `last_heartbeat_at`) are ignored, so
    they cannot reach a response by accident.
    """
    return JobDTO(
        id=UUID(str(row["id"])),
        document_id=UUID(str(row["document_id"])),
        status=str(row["status"]),
        progress=int(row["progress"]),
        mode=str(row["mode"]),
        created_at=_as_datetime(row["created_at"]),
        current_step=_as_optional_text(row.get("current_step")),
        file_name=_as_optional_text(row.get("file_name")),
        service=_as_optional_text(row.get("service")),
        service_version=_as_optional_text(row.get("service_version")),
        evaluation_name=_as_optional_text(row.get("evaluation_name")),
        default_owner_name=_as_optional_text(row.get("default_owner_name")),
        report_date=_as_optional_date(row.get("report_date")),
        due_date=_as_optional_date(row.get("due_date")),
        started_at=_as_optional_datetime(row.get("started_at")),
        finished_at=_as_optional_datetime(row.get("finished_at")),
        duration_ms=_as_optional_int(row.get("duration_ms")),
        error_message=_as_optional_text(row.get("error_message")),
        activities=tuple(_activity_to_dto(activity) for activity in (row.get("activities") or ())),
        retry_count=int(row.get("retry_count") or 0),
    )


def _activity_to_dto(activity: Mapping[str, Any]) -> JobActivityDTO:
    """Map one activity row to the output DTO."""
    return JobActivityDTO(
        report_id=str(activity["report_id"]),
        type=str(activity["type"]),
        message=_as_optional_text(activity.get("message")),
        start_page=_as_optional_int(activity.get("start_page")),
        end_page=_as_optional_int(activity.get("end_page")),
        duration_ms=_as_optional_int(activity.get("duration_ms")),
        created_at=_as_datetime(activity["created_at"]),
    )


def _as_optional_text(value: Any) -> str | None:
    """Return the value as text, or `None` when the column is empty."""
    if value is None:
        return None
    return str(value)


def _as_optional_int(value: Any) -> int | None:
    """Return the value as an integer, or `None` when the column is empty."""
    if value is None:
        return None
    return int(value)


def _as_datetime(value: Any) -> datetime:
    """Return the value as a timestamp.

    PostgREST and the database functions return timestamps as ISO 8601 text,
    so the text is parsed here instead of being carried to the adapter.
    """
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _as_optional_datetime(value: Any) -> datetime | None:
    """Return the value as a timestamp, or `None` when the column is empty."""
    if value is None:
        return None
    return _as_datetime(value)


def _as_optional_date(value: Any) -> date | None:
    """Return the value as a date, or `None` when the column is empty."""
    if value is None:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return date.fromisoformat(str(value))
