"""HTTP contracts for job tracking."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator

from app.adapters.http.schemas.base import ApiModel


class ActivityRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")
    report_id: str = Field(min_length=1, max_length=100)
    type: Literal["extraction", "chunk", "reduce", "persistence"]
    message: str = Field(default="", max_length=240)
    start_page: int | None = Field(default=None, ge=1)
    end_page: int | None = Field(default=None, ge=1)
    duration_ms: int | None = Field(default=None, ge=0, le=2_147_483_647)

    @field_validator("message")
    @classmethod
    def message_without_document_content(cls, message: str) -> str:
        """Allow only known status messages, never free text from the PDF."""
        allowed = (
            r"Analysis queued\.",
            r"Text extracted locally\.",
            r"Block \d+ of \d+ completed\.",
            r"Consolidation \d+ of \d+\.",
            r"Analysis ended with an error\.",
        )
        if message and not any(re.fullmatch(pattern, message) for pattern in allowed):
            raise ValueError("Activity must be a status message, not free text")
        return message


class ReportJobRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["in_progress", "error", "canceled"] = "in_progress"
    progress: int = Field(ge=0, le=100)
    current_step: str | None = Field(default=None, max_length=160)
    error_message: str | None = Field(default=None, max_length=500)
    activities: list[ActivityRequest] = Field(default_factory=list, max_length=50)

    @field_validator("current_step")
    @classmethod
    def step_without_document_content(cls, step: str | None) -> str | None:
        """Restrict the step to stage and progress labels, not PDF excerpts."""
        if step is None:
            return None
        allowed = (
            r"Analysis started",
            r"Extracting text",
            r"Analysis stopped",
            r"Block \d+ of \d+ analyzed\. Pages \d+-\d+\.",
            r"Consolidating partial summaries: \d+ of \d+\.",
        )
        if not any(re.fullmatch(pattern, step) for pattern in allowed):
            raise ValueError("The step must be a safe progress label")
        return step

    @field_validator("error_message")
    @classmethod
    def generic_error(cls, message: str | None) -> str | None:
        if message not in (
            None,
            "Analysis failed in the browser.",
            "The job was canceled by the user.",
        ):
            raise ValueError("The job error message must be generic")
        return message

    def to_dict(self) -> dict[str, object]:
        return self.model_dump(mode="json")


class OpenJobRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")
    document_id: UUID


class ActivityResource(ApiModel):
    report_id: str
    type: str
    message: str | None
    start_page: int | None
    end_page: int | None
    duration_ms: int | None
    created_at: datetime


class JobResource(ApiModel):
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
    activities: list[ActivityResource] = Field(default_factory=list)
    retry_count: int = 0

    @classmethod
    def from_row(cls, row: dict[str, object]) -> JobResource:
        return cls.model_validate(row)
