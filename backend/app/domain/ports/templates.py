"""Port for extraction templates.

The browser uses the template to build the prompt and JSON Schema: its
`instruction` says what to extract, and its `schema` specifies required
fields. Therefore, the backend needs it **before** validating the result;
without an active template, there is nothing to validate against (HU-07, 7.3).

**Versioning.** The version is a **column in the same table**, not a separate
table: each edit inserts a new row with `version = previous version + 1`, and
previous rows are retained with `active = false`. Therefore, a template is
identified by the pair **(organization_id, name)**: there is no column that
groups versions; the name does that (HU-11, S2).

This object lives here rather than in `domain/entities/` because it is data
returned by the port and has no business rules of its own: it is organization
data.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID


@dataclass(frozen=True)
class ExtractionTemplate:
    """A row in `extraction_templates`: **one version** of a template.

    A null `organization_id` identifies a **system template**: every
    organization can see it, and it is the fallback for organizations that
    have not defined their own. It cannot be edited in the interface (SP-07).

    `active` indicates whether this version is in use. A template may have
    **no active version** (EC-06): this is valid, and analysis returns an
    explicit 422 if the template is used.
    """

    id: UUID
    organization_id: UUID | None
    name: str
    version: int
    instruction: str
    schema: dict[str, Any]
    active: bool = True
    created_at: datetime | None = None


class TemplateRepository(Protocol):
    """Templates visible to the actor.

    The returned database rows are already filtered by RLS: the actor's
    organization templates and system templates.
    """

    async def list_active(self) -> list[ExtractionTemplate]:
        """Active versions visible to the actor.

        This is what the pipeline needs: the template to use for analysis.
        """
        ...

    async def list_visible(self) -> list[ExtractionTemplate]:
        """All versions visible to the actor, active or not.

        The difference from `list_active` is significant: an organization
        template **masks** the system template even when it has no active
        version (HU-11, S10). Inactive versions must also be included to
        determine this.
        """
        ...

    async def get_by_id(self, template_id: UUID) -> ExtractionTemplate | None:
        """The version with this identifier, or `None` if not visible.

        "Not visible" and "does not exist" are equivalent: the RLS policy has
        already filtered out rows from another organization (SP-06).
        """
        ...

    async def count_analyses(self, template_ids: Sequence[UUID]) -> dict[UUID, int]:
        """Number of analyses that used each version.

        Count only analyses **visible to the actor**: the RLS policy on
        `document_analyses`, not application code, determines visibility.
        """
        ...

    async def create(
        self,
        *,
        organization_id: UUID,
        name: str,
        version: int,
        schema: dict[str, Any],
        instruction: str,
    ) -> ExtractionTemplate:
        """Create a template version.

        The server assigns the version and `active`; the client does not
        choose them (CE-01, CE-02).
        """
        ...

    async def edit(
        self,
        *,
        template_id: UUID,
        schema: dict[str, Any],
        instruction: str,
    ) -> ExtractionTemplate:
        """Create a new version and deactivate the previously active one.

        This is **one atomic operation**: if insertion fails, the previous
        version remains active (CA-06). The PostgreSQL function guarantees
        atomicity, not the backend (`SKILL.md` 6.1).
        """
        ...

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
        ...
