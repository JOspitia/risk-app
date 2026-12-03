"""Persistence port for job tracking."""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID


class JobRepository(Protocol):
    async def create(self, document_id: UUID, user_id: UUID) -> dict[str, Any]: ...

    async def list_jobs(self, user_id: UUID, limit: int) -> list[dict[str, Any]]: ...

    async def get(self, job_id: UUID) -> dict[str, Any] | None: ...

    async def report_progress(self, job_id: UUID, report: dict[str, Any]) -> dict[str, Any]: ...
