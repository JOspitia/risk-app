"""PostgREST adapter for jobs, always forwarding the user's JWT."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.adapters.supabase.client import DataClient
from app.domain.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnexpectedError,
)

JOBS_TABLE = "jobs"
DOCUMENTS_TABLE = "documents"
DOCUMENT_COLUMNS = (
    "id,file_name,service,service_version,evaluation_name,default_owner_name,report_date,due_date"
)
JOB_COLUMNS = (
    "id,document_id,user_id,type,status,progress,current_step,mode,"
    "started_at,finished_at,duration_ms,last_heartbeat_at,error_message,created_at"
)


class SupabaseJobRepository:
    def __init__(self, client: DataClient) -> None:
        self._client = client

    async def create(self, document_id: UUID, user_id: UUID) -> dict[str, Any]:
        try:
            row = await self._client.llamar_rpc("open_job", {"p_document_id": str(document_id)})
        except UnexpectedError as error:
            detail = error.detail or ""
            if "job_already_active" in detail:
                raise ConflictError("An active job already exists for this document") from error
            if "retry_limit_reached" in detail:
                raise ConflictError("The retry limit for this document has been reached") from error
            if "document_not_found" in detail:
                raise NotFoundError("The document does not exist") from error
            raise
        if not isinstance(row, dict):
            raise UnexpectedError("Could not open the job")
        return row

    async def get(self, job_id: UUID) -> dict[str, Any] | None:
        try:
            row = await self._client.llamar_rpc("get_job", {"p_job_id": str(job_id)})
        except UnexpectedError as error:
            detail = error.detail or ""
            if "permission_denied" in detail:
                raise ForbiddenError("The documents.view permission is required") from error
            if "job_not_found" in detail:
                raise NotFoundError("The job does not exist") from error
            if "job_not_owned" in detail:
                raise NotFoundError("The job does not exist") from error
            raise
        if not isinstance(row, dict):
            return None
        await self._attach_document_metadata([row])
        return row

    async def list_jobs(self, user_id: UUID, limit: int) -> list[dict[str, Any]]:
        rows = await self._client.seleccionar(
            JOBS_TABLE,
            JOB_COLUMNS,
            {"user_id": f"eq.{user_id}", "deleted_at": "is.null"},
            orden="created_at.desc",
            limite=limit,
        )
        interrupted_jobs = await self._client.seleccionar(
            JOBS_TABLE,
            "document_id",
            {
                "user_id": f"eq.{user_id}",
                "status": "eq.interrupted",
                "deleted_at": "is.null",
            },
            limite=1000,
        )
        retry_count_by_document: dict[str, int] = {}
        for previous in interrupted_jobs:
            document_id = str(previous["document_id"])
            retry_count_by_document[document_id] = retry_count_by_document.get(document_id, 0) + 1
        jobs: list[dict[str, Any]] = []
        for row in rows:
            row["activities"] = []
            # The limit is shown in the interface and enforced atomically by
            # `open_job`; this count is informational only.
            row["retry_count"] = retry_count_by_document.get(
                str(row["document_id"]), 0
            )
            if row["status"] in ("queued", "in_progress"):
                # Listing also detects lazy expirations. Only active jobs need
                # this additional operation.
                updated_job = await self.get(UUID(str(row["id"])))
                if updated_job is not None:
                    row = updated_job
            jobs.append(row)
        await self._attach_document_metadata(jobs)
        return jobs

    async def _attach_document_metadata(self, jobs: list[dict[str, Any]]) -> None:
        """Attach visible pentest metadata without exposing identifiers in the UI."""
        document_ids = list(dict.fromkeys(str(row["document_id"]) for row in jobs))
        if not document_ids:
            return
        documents = await self._client.seleccionar(
            DOCUMENTS_TABLE,
            DOCUMENT_COLUMNS,
            {"id": f"in.({','.join(document_ids)})", "deleted_at": "is.null"},
            limite=len(document_ids),
        )
        by_id = {str(document["id"]): document for document in documents}
        for job in jobs:
            document = by_id.get(str(job["document_id"]), {})
            for field in (
                "file_name",
                "service",
                "service_version",
                "evaluation_name",
                "default_owner_name",
                "report_date",
                "due_date",
            ):
                job[field] = document.get(field)

    async def report_progress(self, job_id: UUID, report: dict[str, Any]) -> dict[str, Any]:
        try:
            row = await self._client.llamar_rpc(
                "report_job",
                {"p_job_id": str(job_id), "p_report": report},
            )
        except UnexpectedError as error:
            detail = error.detail or ""
            if "job_closed" in detail:
                raise ConflictError("The job is already closed") from error
            if "job_not_owned" in detail:
                from app.domain.errors import ForbiddenError

                raise ForbiddenError("The job does not belong to the user") from error
            raise
        if not isinstance(row, dict):
            raise UnexpectedError("Could not report job progress")
        return row
