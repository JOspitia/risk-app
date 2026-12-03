"""HTTP contracts for job tracking."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator

from app.adapters.http.schemas.base import ApiModel


class ActividadRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")
    report_id: str = Field(min_length=1, max_length=100)
    type: Literal["extraction", "chunk", "reduce", "persistence"]
    message: str = Field(default="", max_length=240)
    start_page: int | None = Field(default=None, ge=1)
    end_page: int | None = Field(default=None, ge=1)
    duration_ms: int | None = Field(default=None, ge=0, le=2_147_483_647)

    @field_validator("message")
    @classmethod
    def mensaje_sin_contenido_documental(cls, message: str) -> str:
        """Allow only known status messages, never free text from the PDF."""
        permitidos = (
            r"Analysis queued\.",
            r"Text extracted locally\.",
            r"Block \d+ of \d+ completed\.",
            r"Consolidation \d+ of \d+\.",
            r"Analysis ended with an error\.",
        )
        if message and not any(re.fullmatch(patron, message) for patron in permitidos):
            raise ValueError("Activity must be a status message, not free text")
        return message


class ReportarTrabajoRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["in_progress", "error", "canceled"] = "in_progress"
    progress: int = Field(ge=0, le=100)
    current_step: str | None = Field(default=None, max_length=160)
    error_message: str | None = Field(default=None, max_length=500)
    activities: list[ActividadRequest] = Field(default_factory=list, max_length=50)

    @field_validator("current_step")
    @classmethod
    def paso_sin_contenido_documental(cls, paso: str | None) -> str | None:
        """Restrict the step to stage and progress labels, not PDF excerpts."""
        if paso is None:
            return None
        permitidos = (
            r"Analysis started",
            r"Extracting text",
            r"Analysis stopped",
            r"Block \d+ of \d+ analyzed\. Pages \d+-\d+\.",
            r"Consolidating partial summaries: \d+ of \d+\.",
        )
        if not any(re.fullmatch(patron, paso) for patron in permitidos):
            raise ValueError("The step must be a safe progress label")
        return paso

    @field_validator("error_message")
    @classmethod
    def error_generico(cls, message: str | None) -> str | None:
        if message not in (
            None,
            "Analysis failed in the browser.",
            "The job was canceled by the user.",
        ):
            raise ValueError("The job error message must be generic")
        return message

    def a_dict(self) -> dict[str, object]:
        return self.model_dump(mode="json")


class AbrirTrabajoRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")
    document_id: UUID


class ActividadResource(ApiModel):
    report_id: str
    type: str
    message: str | None
    start_page: int | None
    end_page: int | None
    duration_ms: int | None
    created_at: datetime


class TrabajoResource(ApiModel):
    id: UUID
    document_id: UUID
    file_name: str | None = None
    service: str | None = None
    service_version: str | None = None
    evaluation_name: str | None = None
    default_owner_name: str | None = None
    report_date: date | None = None
    due_date: date | None = None
    status: str
    progress: int
    current_step: str | None
    mode: str
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None
    error_message: str | None
    created_at: datetime
    activities: list[ActividadResource] = Field(default_factory=list)
    retry_count: int = 0

    @classmethod
    def from_row(cls, row: dict[str, object]) -> TrabajoResource:
        return cls.model_validate(row)
