"""The template filter includes current and historical analyses."""

from __future__ import annotations

from uuid import UUID

import pytest

from app.adapters.supabase.documents import DocumentRepositorySupabase

TEMPLATE_ID = UUID("9f0c0000-0000-0000-0000-000000000000")
CURRENT_DOCUMENT_ID = UUID("d1c00000-0000-0000-0000-000000000000")
HISTORICAL_DOCUMENT_ID = UUID("d2c00000-0000-0000-0000-000000000000")


class FakeDataClient:
    """Test double that keeps rows separated by table."""

    async def select(
        self,
        table: str,
        columns: str,
        filters: dict[str, str],
        *,
        limit: int | None = None,
    ) -> list[dict[str, str]]:
        assert columns == "document_id"
        assert filters == {"template_id": f"eq.{TEMPLATE_ID}"}
        assert limit == 1000
        if table == "document_analyses":
            return [{"document_id": str(CURRENT_DOCUMENT_ID)}]
        if table == "analysis_history":
            return [
                {"document_id": str(HISTORICAL_DOCUMENT_ID)},
                {"document_id": str(CURRENT_DOCUMENT_ID)},
            ]
        raise AssertionError(f"Unexpected table: {table}")


@pytest.mark.asyncio
async def test_template_filter_includes_current_and_history_without_duplicates() -> None:
    repository = DocumentRepositorySupabase(FakeDataClient())  # type: ignore[arg-type]

    documents = await repository._documents_for_template(TEMPLATE_ID)

    assert documents == [CURRENT_DOCUMENT_ID, HISTORICAL_DOCUMENT_ID]
