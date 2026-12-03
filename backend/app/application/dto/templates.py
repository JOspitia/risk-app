"""DTOs for extraction templates.

Use cases **return DTOs, not entities**: the HTTP resource decides which
fields are exposed, and the domain knows nothing about JSON (`SKILL.md` 1.5
and 1.8).

Five DTOs:

1. `CreateTemplateCommand`: template creation requested by the client.
2. `EditTemplateCommand`: template edit requested by the client. **The
   name is not part of the contract**: editing creates a new version; it does
   not rename the template (HU-11, S2).
3. `ChangeTemplateVersionCommand`: the version to activate or deactivate.
4. `TemplateResourceDTO`: the template as seen by the client.
5. `TemplateDetailDTO`: the template and its version history.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class CreateTemplateCommand:
    """Template data requested by the client for creation.

    The organization is **not** sent: it comes from the actor's context. Any
    organization supplied by the client is ignored (CE-04).
    """

    name: str
    instruction: str
    schema: dict[str, Any]


@dataclass(frozen=True)
class EditTemplateCommand:
    """Template data requested by the client for editing.

    `name` is accepted and **ignored**: editing creates a new version of
    the same template, not a template with a different name (HU-11, S2).
    """

    instruction: str
    schema: dict[str, Any]
    name: str | None = None


@dataclass(frozen=True)
class ChangeTemplateVersionCommand:
    """Which version of which template to activate or deactivate."""

    template_id: UUID
    version: int
    activate: bool


@dataclass(frozen=True)
class TemplateResourceDTO:
    """A template as seen by the client.

    A null `organization_id` identifies a system template. `is_system`
    states this explicitly so the interface can distinguish the two without
    interpreting the null value (EC-02).
    """

    template_id: UUID
    name: str
    version: int
    active: bool
    organization_id: UUID | None
    is_system: bool
    instruction: str
    schema: dict[str, Any]


@dataclass(frozen=True)
class TemplateFilterOptionDTO:
    """A template version used to filter analyzed documents."""

    template_id: UUID
    name: str
    version: int
    active: bool
    is_system: bool
    analysis: int


@dataclass(frozen=True)
class TemplateVersionDTO:
    """A version in a template's history.

    `analysis` is the number of analyses that used **this** version.
    Deactivating a version does not delete analyses: they remain queryable and
    show which version they used (CA-07, S11).
    """

    version: int
    active: bool
    instruction: str
    schema: dict[str, Any]
    analysis: int
    created_at: datetime | None


@dataclass(frozen=True)
class TemplateDetailDTO:
    """A template and its version history, from newest to oldest."""

    template_id: UUID
    name: str
    version: int
    active: bool
    organization_id: UUID | None
    is_system: bool
    versions: list[TemplateVersionDTO]
