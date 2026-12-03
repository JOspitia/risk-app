"""HTTP contracts for extraction templates.

The resource is **the security boundary**: it determines which fields are
exposed. The client receives what it needs from the template (name, version,
active status, organization, instruction, and schema) and **no** internal
data: neither `deleted_at`, the `created_at` of the edited version, nor
analysis-history rows.

**Values sent by the client and ignored by the backend.** `version` and
`active` are not part of the request body; the server assigns them (CE-01,
CE-02). The edit request accepts and ignores `name` because editing does
not rename a template: it creates a new version with the same name (HU-11, S2).

**`schema` is an arbitrary JSON object.** The backend validates it against
the subset supported by the engine and returns 422 naming the unsupported
construct (SP-03).

**Why the attribute is `json_schema`.** The public contract name is `schema`,
but `BaseModel` already defines a `schema` method, so a field with that name
shadows it. The attribute is therefore `json_schema` and the public name is
kept on the wire through `Field(alias="schema")`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from app.adapters.http.schemas.base import ApiModel
from app.application.dto.templates import (
    CreateTemplateCommand,
    EditTemplateCommand,
    TemplateDetailDTO,
    TemplateFilterOptionDTO,
    TemplateResourceDTO,
    TemplateVersionDTO,
)
from app.application.use_cases.templates import ActiveTemplateDTO
from app.domain.services.template_schema_validation import MAX_TEMPLATE_INSTRUCTION_LENGTH


class ActiveTemplateResource(ApiModel):
    """The template the browser uses to build the prompt and schema.

    This is the API security boundary: expose only what the client needs, not
    the internal `organization_id` or `name`.
    """

    model_config = ConfigDict(extra="forbid")

    template_id: UUID
    version: int
    instruction: str
    json_schema: dict[str, Any] = Field(alias="schema")

    @classmethod
    def from_dto(cls, dto: ActiveTemplateDTO) -> ActiveTemplateResource:
        return cls(
            template_id=dto.template_id,
            version=dto.version,
            instruction=dto.instruction,
            schema=dto.schema,
        )


class TemplateResource(ApiModel):
    """A template as seen by the client.

    A null `organization_id` identifies a system template. `is_system`
    states this explicitly so the interface does not need to interpret null
    (EC-02).
    """

    model_config = ConfigDict(extra="forbid")

    template_id: UUID = Field(description="Identifier of the displayed version")
    name: str
    version: int = Field(description="Template version")
    active: bool = Field(description="True if this version is in use")
    organization_id: UUID | None = Field(
        description="Template organization. Null identifies a system template"
    )
    is_system: bool
    instruction: str
    json_schema: dict[str, Any] = Field(alias="schema")

    @classmethod
    def from_dto(cls, dto: TemplateResourceDTO) -> TemplateResource:
        return cls(
            template_id=dto.template_id,
            name=dto.name,
            version=dto.version,
            active=dto.active,
            organization_id=dto.organization_id,
            is_system=dto.is_system,
            instruction=dto.instruction,
            schema=dto.schema,
        )


class TemplateFilterOptionResource(ApiModel):
    """Template version associated with zero or more visible analyses."""

    model_config = ConfigDict(extra="forbid")

    template_id: UUID
    name: str
    version: int
    active: bool
    is_system: bool
    analysis: int = Field(alias="analyses", description="Visible analyses that used this version")

    @classmethod
    def from_dto(cls, dto: TemplateFilterOptionDTO) -> TemplateFilterOptionResource:
        return cls(
            template_id=dto.template_id,
            name=dto.name,
            version=dto.version,
            active=dto.active,
            is_system=dto.is_system,
            analyses=dto.analysis,
        )


class TemplateVersionResource(ApiModel):
    """A version in a template's history.

    `analyses` is the number of analyses that used this version. Deactivating
    a version does not delete analyses: they remain queryable and show which
    version they used (CA-07, S11).
    """

    model_config = ConfigDict(extra="forbid")

    version: int
    active: bool
    instruction: str
    json_schema: dict[str, Any] = Field(alias="schema")
    analysis: int = Field(alias="analyses", description="Analyses that used this version")
    created_at: datetime | None = None

    @classmethod
    def from_dto(cls, dto: TemplateVersionDTO) -> TemplateVersionResource:
        return cls(
            version=dto.version,
            active=dto.active,
            instruction=dto.instruction,
            schema=dto.schema,
            analyses=dto.analysis,
            created_at=dto.created_at,
        )


class TemplateDetailResource(ApiModel):
    """A template and its version history, from newest to oldest."""

    model_config = ConfigDict(extra="forbid")

    template_id: UUID
    name: str
    version: int = Field(description="Active version, or the latest version if none is active")
    active: bool
    organization_id: UUID | None
    is_system: bool
    versions: list[TemplateVersionResource]

    @classmethod
    def from_dto(cls, dto: TemplateDetailDTO) -> TemplateDetailResource:
        return cls(
            template_id=dto.template_id,
            name=dto.name,
            version=dto.version,
            active=dto.active,
            organization_id=dto.organization_id,
            is_system=dto.is_system,
            versions=[TemplateVersionResource.from_dto(version) for version in dto.versions],
        )


class _TemplateWriteRequest(ApiModel):
    """Base that discards only server-assigned control fields."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def ignore_controlled_fields(cls, values: Any) -> Any:
        """Ignore authoritative metadata without accepting misspelled fields."""
        if not isinstance(values, dict):
            return values
        return {
            key: value
            for key, value in values.items()
            if key
            not in {
                "version",
                "active",
                "organization_id",
            }
        }


class CreateTemplateRequest(_TemplateWriteRequest):
    """Request body for creating a template.

    Ignore client-supplied `version`, `active`, and `organization_id`: the
    server assigns them or derives them from the actor's context (CE-01, CE-04).

    `instruction` has a coarse limit here and a precise limit in the domain:
    `MAX_TEMPLATE_INSTRUCTION_LENGTH` (4000) is enforced, and the backend returns 422
    with code `invalid_template_instruction` (SP-05).
    """

    name: str = Field(min_length=1, max_length=120)
    instruction: str = Field(
        min_length=1,
        max_length=20000,
        description=(
            "Extraction instruction. The backend enforces a maximum of "
            f"{MAX_TEMPLATE_INSTRUCTION_LENGTH} characters"
        ),
    )
    json_schema: dict[str, Any] = Field(
        alias="schema",
        description="JSON Schema for the fields requested from the model",
    )

    def to_command(self) -> CreateTemplateCommand:
        """Map the request to the use-case command."""
        return CreateTemplateCommand(
            name=self.name,
            instruction=self.instruction,
            schema=self.json_schema,
        )


class EditTemplateRequest(_TemplateWriteRequest):
    """Request body for editing a template.

    `name` is accepted and **ignored**: editing creates a new version of
    the same template, not a template with a different name (HU-11, S2).
    """

    name: str | None = Field(
        default=None,
        max_length=120,
        description="Accepted and IGNORED: editing does not change the name",
    )
    instruction: str = Field(
        min_length=1,
        max_length=20000,
        description=(
            "Extraction instruction. The backend enforces a maximum of "
            f"{MAX_TEMPLATE_INSTRUCTION_LENGTH} characters"
        ),
    )
    json_schema: dict[str, Any] = Field(
        alias="schema",
        description="JSON Schema for the fields requested from the model",
    )

    def to_command(self) -> EditTemplateCommand:
        """Map the request to the use-case command."""
        return EditTemplateCommand(
            instruction=self.instruction,
            schema=self.json_schema,
            name=self.name,
        )
