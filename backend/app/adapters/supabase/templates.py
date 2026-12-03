"""Extraction-template output adapter.

Reads use PostgREST with the **user's JWT**: the RLS policy, not application
code, determines which rows are visible (the actor's organization and system rows).

The repository maps rows, not policies: the use case checks permissions
(`SKILL.md` 9.1).

**Versioning writes use RPC.** Editing a template deactivates the active
version and inserts the new one: if these were separate requests, a failure
in the second would leave the template without an active version. The
PostgreSQL function guarantees atomicity (`SKILL.md` 6.1) and checks
permissions **in its body** (ADR-30, ADR-37).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.columns import TEMPLATE_COLUMNS
from app.domain.errors import (
    ForbiddenError,
    NotFoundError,
    UnexpectedError,
)
from app.domain.ports.templates import ExtractionTemplate

TEMPLATES_TABLE = "extraction_templates"

# Tables recording which analyses used a version. Count both: an analysis
# replaced by a reanalysis still used that version (CA-07, S11).
ANALYSIS_TABLES = ("document_analyses", "analysis_history")

# Database RPC functions that version a template.
EDIT_FUNCTION_NAME = "edit_template"
CHANGE_ACTIVE_FUNCTION_NAME = "activate_template_version"

# Markers used by the Postgres function to reject an operation. Each maps to a
# domain error with its own status: the function reports what happened, and
# this adapter maps it to the API response (`adapters/supabase/jobs.py` does
# the same for its markers).
TEMPLATE_NOT_FOUND_MARK = "template_not_found"
SYSTEM_TEMPLATE_MARK = "system_template_not_editable"
VERSION_NOT_FOUND_MARK = "version_not_found"
NO_PERMISSION_MARK = "template_edit_permission_required"


class TemplateRepositorySupabase:
    """Implement the template port with end-user RLS."""

    def __init__(self, client: DataClient) -> None:
        self._client = client

    async def list_active(self) -> list[ExtractionTemplate]:
        """Return active templates visible to the actor.

        Do **not** filter by `organization_id` here: the RLS policy already
        allows the actor's organization and system templates, and adding an
        application filter would duplicate the same decision with a separate rule.
        """
        rows = await self._client.select(
            TEMPLATES_TABLE,
            TEMPLATE_COLUMNS,
            {
                "active": "eq.true",
                "deleted_at": "is.null",
            },
            order="version.desc",
        )
        return [_to_template(row) for row in rows]

    async def list_visible(self) -> list[ExtractionTemplate]:
        """Return all visible versions, active or inactive.

        The difference from `list_active` is significant: an organization
        template **masks** the system template even when none of its versions
        is active. Inactive versions must also be included to determine this
        (HU-11, S10).
        """
        rows = await self._client.select(
            TEMPLATES_TABLE,
            TEMPLATE_COLUMNS,
            {"deleted_at": "is.null"},
            order="version.desc",
        )
        return [_to_template(row) for row in rows]

    async def get_by_id(self, template_id: UUID) -> ExtractionTemplate | None:
        """Return the version with this identifier, or `None` if not visible.

        "Not visible" and "does not exist" are equivalent: RLS has already
        filtered out rows belonging to another organization (SP-06).
        """
        rows = await self._client.select(
            TEMPLATES_TABLE,
            TEMPLATE_COLUMNS,
            {"id": f"eq.{template_id}", "deleted_at": "is.null"},
            limit=1,
        )
        if not rows:
            return None
        return _to_template(rows[0])

    async def count_analyses(self, template_ids: Sequence[UUID]) -> dict[UUID, int]:
        """Count analyses that used each version.

        Count only analyses **visible to the actor**: the `document_analyses`
        RLS policy determines visibility, not application code.
        """
        if not template_ids:
            return {}
        ids = ",".join(str(template_id) for template_id in template_ids)
        counts: dict[UUID, int] = {}
        for table in ANALYSIS_TABLES:
            rows = await self._client.select(
                table,
                "template_id",
                {"template_id": f"in.({ids})"},
            )
            for row in rows:
                identifier = row.get("template_id")
                if identifier is None:
                    continue
                key = UUID(str(identifier))
                counts[key] = counts.get(key, 0) + 1
        return counts

    async def create(
        self,
        *,
        organization_id: UUID,
        name: str,
        version: int,
        schema: dict[str, Any],
        instruction: str,
    ) -> ExtractionTemplate:
        """Create version 1 of a template as active.

        The backend generates the identifier so it can return the created row.
        The database can also generate it, but then the row would need to be
        read again to retrieve it.
        """
        template_id = uuid4()
        await self._client.insert(
            TEMPLATES_TABLE,
            {
                "id": str(template_id),
                "organization_id": str(organization_id),
                "name": name,
                "version": version,
                "schema": schema,
                "instruction": instruction,
                "active": True,
            },
        )
        created = await self.get_by_id(template_id)
        if created is None:  # pragma: no cover - the row was just inserted
            raise UnexpectedError("Could not read the template that was created")
        return created

    async def edit(
        self,
        *,
        template_id: UUID,
        schema: dict[str, Any],
        instruction: str,
    ) -> ExtractionTemplate:
        """Create a new version and deactivate the previously active one.

        This is **one atomic operation**: if insertion fails, the previous
        version remains active (CA-06).
        """
        row = await self._call(
            EDIT_FUNCTION_NAME,
            {
                "p_template_id": str(template_id),
                "p_schema": schema,
                "p_instruction": instruction,
            },
        )
        return _to_template(row)

    async def change_active_version(
        self,
        *,
        template_id: UUID,
        version: int,
        activate: bool,
    ) -> ExtractionTemplate:
        """Activate or deactivate a template version.

        This is also one atomic operation: activation deactivates the current
        version and activates the selected one (SP-10).
        """
        row = await self._call(
            CHANGE_ACTIVE_FUNCTION_NAME,
            {
                "p_template_id": str(template_id),
                "p_version": version,
                "p_activate": activate,
            },
        )
        return _to_template(row)

    async def _call(self, function: str, body: dict[str, Any]) -> dict[str, Any]:
        """Call the RPC and map its rejections to domain errors.

        The PostgreSQL function determines what happened and returns a marker;
        this adapter maps it to the corresponding error. Domain errors are
        **not wrapped**: each retains its status and code (`SKILL.md` 12.6).
        """
        try:
            row = await self._client.call_rpc(function, body)
        except UnexpectedError as error:
            detail = error.detail or ""
            if TEMPLATE_NOT_FOUND_MARK in detail:
                raise NotFoundError("The template does not exist") from error
            if SYSTEM_TEMPLATE_MARK in detail:
                raise ForbiddenError(
                    "System templates cannot be edited from the interface"
                ) from error
            if VERSION_NOT_FOUND_MARK in detail:
                raise NotFoundError("The template version does not exist") from error
            if NO_PERMISSION_MARK in detail:
                raise ForbiddenError("The 'templates.edit' permission is required") from error
            raise
        if not isinstance(row, dict):
            raise UnexpectedError("The operation did not return the template")
        return row


def _to_template(row: dict[str, Any]) -> ExtractionTemplate:
    """Map a row from `extraction_templates` to the port object."""
    organization_id = row.get("organization_id")
    schema = row.get("schema")
    return ExtractionTemplate(
        id=UUID(str(row["id"])),
        organization_id=UUID(str(organization_id)) if organization_id else None,
        name=str(row.get("name") or ""),
        version=int(row.get("version") or 1),
        instruction=str(row.get("instruction") or ""),
        schema=dict(schema) if isinstance(schema, dict) else {},
        active=bool(row.get("active", True)),
        created_at=_to_instant(row.get("created_at")),
    )


def _to_instant(value: Any) -> datetime | None:
    """Convert the timestamp column to a timezone-aware instant.

    PostgREST may return it as ISO-8601 text; the domain expects a `datetime`.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:  # pragma: no cover - the database returns ISO-8601
        return None
