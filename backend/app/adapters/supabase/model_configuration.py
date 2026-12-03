"""AI engine configuration output adapter.

Reading uses two PostgREST queries (one per scope) with the **user's JWT**:
the RLS policy, not application code, determines which rows are visible.

Writes use **RPC**: creation and updates to the same row must happen in **one
atomic operation**, because the partial unique index per scope ensures there
are no duplicate personal configurations (`SKILL.md` 6.1). With two requests
(one to query and one to write), simultaneous saves could create duplicate rows.

The repository maps rows, not policies: the use case checks permissions
(`SKILL.md` 9.1).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.columns import MODEL_CONFIGURATION_COLUMNS
from app.domain.entities.model_configuration import (
    ConfigurationScope,
    EngineConfiguration,
    ExecutionMode,
)

ENGINE_CONFIGURATION_TABLE = "model_configurations"

# Database RPC functions that write the configuration.
SAVE_FUNCTION_NAME = "save_model_configuration"
DELETE_FUNCTION_NAME = "delete_model_configuration"


class EngineConfigurationRepositorySupabase:
    """Implement the engine-configuration port through PostgREST."""

    def __init__(self, client: DataClient) -> None:
        self._client = client

    async def get_by_user(self, user_id: UUID) -> EngineConfiguration | None:
        """Return the actor's personal configuration, or `None` if absent."""
        rows = await self._client.select(
            ENGINE_CONFIGURATION_TABLE,
            MODEL_CONFIGURATION_COLUMNS,
            {
                "user_id": f"eq.{user_id}",
                "scope": "eq.user",
                "deleted_at": "is.null",
            },
            limit=1,
        )
        if not rows:
            return None
        return _to_configuration(rows[0])

    async def get_by_organization(self, organization_id: UUID) -> EngineConfiguration | None:
        """Return the organization's configuration, or `None` if absent."""
        rows = await self._client.select(
            ENGINE_CONFIGURATION_TABLE,
            MODEL_CONFIGURATION_COLUMNS,
            {
                "organization_id": f"eq.{organization_id}",
                "scope": "eq.organization",
                "deleted_at": "is.null",
            },
            limit=1,
        )
        if not rows:
            return None
        return _to_configuration(rows[0])

    async def save(self, configuration: EngineConfiguration) -> None:
        """Save configuration for a scope in one operation."""
        await self._client.call_rpc(
            SAVE_FUNCTION_NAME,
            {
                "p_user_id": _uuid_text(configuration.user_id),
                "p_organization_id": _uuid_text(configuration.organization_id),
                "p_scope": configuration.scope.value,
                "p_model": configuration.model,
                "p_execution_mode": "browser_local",
                "p_chunk_size_pages": configuration.chunk_size_pages,
                "p_overlap_pages": configuration.overlap_pages,
                "p_context_window": configuration.context_window,
                "p_temperature": configuration.temperature,
            },
        )

    async def delete_personal(self) -> None:
        """Delete the actor's personal configuration.

        Deletion is **explicit**: the organization configuration applies again
        after deletion (EC-06). This is not a silent fallback.
        """
        await self._client.call_rpc(DELETE_FUNCTION_NAME, {})


def _to_configuration(row: dict[str, Any]) -> EngineConfiguration:
    """Map a `model_configurations` row to a domain entity."""
    return EngineConfiguration(
        user_id=_uuid_from_text(row.get("user_id")),
        organization_id=_uuid_from_text(row.get("organization_id")),
        scope=ConfigurationScope(str(row["scope"])),
        model=str(row["model"]),
        execution_mode=ExecutionMode(str(row["execution_mode"])),
        chunk_size_pages=int(row["chunk_size_pages"]),
        overlap_pages=int(row["overlap_pages"]),
        context_window=int(row["context_window"]),
        # `numeric` may be returned as text depending on the PostgREST version:
        # compare the number, not its representation.
        temperature=float(row["temperature"]),
    )


def _uuid_text(value: UUID | None) -> str | None:
    return str(value) if value is not None else None


def _uuid_from_text(value: Any) -> UUID | None:
    if value is None:
        return None
    return UUID(str(value))
