"""Read an organization through the authenticated user's PostgREST client."""

from uuid import UUID

from app.adapters.supabase.client import DataClient

ORGANIZATION_NAME_COLUMNS = "name"


class OrganizationNameReaderSupabase:
    def __init__(self, client: DataClient) -> None:
        self._client = client

    async def get_name(self, organization_id: UUID) -> str | None:
        rows = await self._client.select(
            "organizations",
            ORGANIZATION_NAME_COLUMNS,
            {"id": f"eq.{organization_id}"},
            limit=1,
        )
        return str(rows[0]["name"]) if rows else None
