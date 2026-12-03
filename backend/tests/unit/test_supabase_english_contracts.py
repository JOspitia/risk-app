"""Regression tests for English SQL contracts after ADR-74."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.adapters.supabase.documents import _map_document
from app.adapters.supabase.documents import _map_function_error as map_document_function_error
from app.adapters.supabase.jobs import SupabaseJobRepository
from app.adapters.supabase.reanalysis import _map_function_error as map_reanalysis_function_error
from app.adapters.supabase.risks import RiskRepositorySupabase
from app.adapters.supabase.templates import PlantillaRepositorySupabase
from app.domain.errors import (
    ConflictError,
    DocumentNotArchivedError,
    ForbiddenError,
    NotFoundError,
    UnexpectedError,
)

pytestmark = pytest.mark.unit


class FakeDataClient:
    def __init__(self, error: str | None = None) -> None:
        self.error = error
        self.queries: list[tuple[str, dict[str, str]]] = []
        self.rpc_calls: list[tuple[str, dict[str, Any]]] = []

    async def call_rpc(self, funcion: str, cuerpo: dict[str, Any]) -> Any:
        self.rpc_calls.append((funcion, cuerpo))
        if self.error:
            raise UnexpectedError(detail=self.error)
        if funcion in {"list_risk_responses", "list_pentest_response_files"}:
            return [
                {
                    "id": "response-id",
                    "file_name": "answer.pdf",
                    "file_path": "private/path",
                    "size_bytes": 42,
                    "created_at": "2026-11-30T00:00:00Z",
                }
            ]
        return {}

    async def select(
        self, table: str, columns: str, filters: dict[str, str], **kwargs: Any
    ) -> list[dict[str, Any]]:
        self.queries.append((table, filters))
        if table == "risk_responses":
            return [
                {
                    "id": "response-id",
                    "file_name": "answer.pdf",
                    "file_path": "private/path",
                    "size_bytes": 42,
                    "created_at": "2026-11-30T00:00:00Z",
                    "risks": {"id": "risk-id", "key": "R-1", "title": "Finding", "data": {}},
                }
            ]
        return []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("marker", "expected"),
    [
        ("job_already_active", ConflictError),
        ("retry_limit_reached", ConflictError),
        ("document_not_found", NotFoundError),
    ],
)
async def test_job_rpc_markers_match_english_sql(marker: str, expected: type[Exception]) -> None:
    with pytest.raises(expected):
        await SupabaseJobRepository(FakeDataClient(marker)).create(UUID(int=1), UUID(int=2))


@pytest.mark.asyncio
async def test_job_queries_use_english_status_literals() -> None:
    client = FakeDataClient()
    await SupabaseJobRepository(client).list_jobs(UUID(int=1), 10)
    assert client.queries[1][1]["status"] == "eq.interrupted"


@pytest.mark.parametrize(
    ("marker", "expected"),
    [
        ("permission_denied", ForbiddenError),
        ("document_not_found", NotFoundError),
        ("document_not_archived", DocumentNotArchivedError),
        ("job_already_active", ConflictError),
    ],
)
def test_reanalysis_markers_match_english_sql(marker: str, expected: type[Exception]) -> None:
    assert isinstance(map_reanalysis_function_error(UnexpectedError(detail=marker)), expected)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("marker", "expected"),
    [
        ("template_not_found", NotFoundError),
        ("system_template_not_editable", ForbiddenError),
        ("version_not_found", NotFoundError),
        ("template_edit_permission_required", ForbiddenError),
    ],
)
async def test_template_rpc_markers_match_english_sql(
    marker: str, expected: type[Exception]
) -> None:
    with pytest.raises(expected):
        await PlantillaRepositorySupabase(FakeDataClient(marker))._llamar("edit_template", {})


def test_analysis_rpc_rejections_match_english_sql() -> None:
    assert isinstance(
        map_document_function_error(
            UnexpectedError(detail="Document not found or does not belong to the user")
        ),
        NotFoundError,
    )
    assert isinstance(
        map_document_function_error(UnexpectedError(detail="Permission to analyze is required")),
        ForbiddenError,
    )


@pytest.mark.asyncio
async def test_pentest_responses_keep_risk_association_and_map_english_columns() -> None:
    result = await RiskRepositorySupabase(FakeDataClient()).list_pentest_responses(UUID(int=3))
    assert result[0]["file_name"] == "answer.pdf"
    assert result[0]["risks"] == {
        "id": "risk-id",
        "key": "R-1",
        "title": "Finding",
        "data": {},
    }


@pytest.mark.asyncio
async def test_pentest_response_files_map_english_rpc_columns() -> None:
    result = await RiskRepositorySupabase(FakeDataClient()).list_pentest_response_files(UUID(int=3))
    assert result == [
        {
            "id": "response-id",
            "file_name": "answer.pdf",
            "file_path": "private/path",
            "size_bytes": 42,
            "created_at": "2026-11-30T00:00:00Z",
        }
    ]


def test_document_status_fallback_matches_sql_enum() -> None:
    row = {
        "id": str(UUID(int=1)),
        "user_id": str(UUID(int=2)),
        "organization_id": None,
        "file_name": "file.pdf",
        "sha256_hash": "hash",
        "total_pages": None,
        "processing_mode": "browser",
        "status": None,
        "error_message": None,
        "created_at": "2026-11-30T00:00:00+00:00",
        "file_path": None,
        "size_bytes": 0,
        "mime_type": "application/pdf",
        "archived_at": None,
    }
    assert _map_document(row).status == "in_progress"
