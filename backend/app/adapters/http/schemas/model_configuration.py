"""Resources and requests for AI engine configuration.

The resource is **the security boundary**: it determines which fields are
exposed. Configuration contains no sensitive data, but it does have a field
the client **cannot** write: chunk size.

**Chunk size is accepted and ignored.** The client may send it (a screen that
displays it must be able to submit it), but the saved value is **derived**
from the model's context window (CA-02, CE-01). The field exists in the
request but is unused by design: the formula determines the single value.

`extra = "forbid"` is a deliberate project decision (`SKILL.md` 1.3): a
client that sends an unknown key receives 422 instead of a silent 400.
"""

from __future__ import annotations

from typing import Literal

from pydantic import ConfigDict, Field

from app.adapters.http.schemas.base import ApiModel
from app.application.dto.model_configuration import (
    EngineConfigurationDTO,
    EngineModelDTO,
    SaveEngineConfigurationCommand,
)


class EngineConfigurationResource(ApiModel):
    """The effective engine configuration and its source.

    `model_source` identifies the source of each value: `user`,
    `organization`, or `default` (CA-01, SP-07).
    """

    model: str = Field(description="Engine model currently in use")
    model_source: str = Field(description="Model source: user | organization | default")
    execution_mode: str = Field(description="Where the engine runs. In v1, only the browser")
    context_window: int = Field(description="Context tokens requested from the model")
    chunk_size_pages: int = Field(description="Pages per block. Derived, not editable")
    chunk_size_pages_derived: bool = Field(
        description="True when chunk size is a derived value",
    )
    overlap_pages: int = Field(description="Overlap pages between blocks")
    temperature: float = Field(description="Generation temperature")
    model_available: bool = Field(
        description="False when the saved model is no longer in the catalog (SP-08)",
    )
    suggested_model: str = Field(description="Model suggested by the system")
    can_use_suggested: bool = Field(
        description="True when the suggested model is still available in the catalog",
    )

    @classmethod
    def from_model(cls, dto: EngineConfigurationDTO) -> EngineConfigurationResource:
        return cls(
            model=dto.model,
            model_source=dto.model_source,
            execution_mode=dto.execution_mode,
            context_window=dto.context_window,
            chunk_size_pages=dto.chunk_size_pages,
            chunk_size_pages_derived=dto.chunk_size_pages_derived,
            overlap_pages=dto.overlap_pages,
            temperature=dto.temperature,
            model_available=dto.model_available,
            suggested_model=dto.suggested_model,
            can_use_suggested=dto.can_use_suggested,
        )


class EngineModelResource(ApiModel):
    """A catalog model with information the browser needs to make a decision."""

    key: str = Field(description="Model identifier in WebLLM")
    name: str
    context_window: int = Field(description="Model context tokens")
    estimated_vram_mb: int = Field(description="Estimated video memory, in megabytes")
    requires_shader_f16: bool
    thinking_mode: bool = Field(
        description="True if the model generates reasoning tokens (Qwen3 family)",
    )
    recommended_for_extraction: bool
    note: str | None = None
    provider: str = "webllm"
    status: str = "active"

    @classmethod
    def from_model(cls, dto: EngineModelDTO) -> EngineModelResource:
        return cls(
            key=dto.key,
            name=dto.name,
            context_window=dto.context_window,
            estimated_vram_mb=dto.estimated_vram_mb,
            requires_shader_f16=dto.requires_shader_f16,
            thinking_mode=dto.thinking_mode,
            recommended_for_extraction=dto.recommended_for_extraction,
            note=dto.note,
            provider=dto.provider,
            status=dto.status,
        )


class SaveEngineConfigurationRequest(ApiModel):
    """Save engine configuration.

    `scope` determines whether to save the personal preference or
    organization policy. **The permission determines whether it is allowed**:
    the client requests a scope and the backend grants or denies it (CE-04, SP-01).

    `context_window`, `temperature`, and `overlap_pages` are validated in
    the domain, not here. This preserves the specific error codes recognized
    by the UI (`invalid_context_window`, `temperature_out_of_range`,
    `invalid_overlap`) instead of a generic schema-validation code.
    """

    scope: Literal["user", "organization"] = Field(
        default="user",
        description="Scope of the configuration to save",
    )
    model: str = Field(min_length=1, max_length=120)
    execution_mode: str = Field(
        default="browser_local",
        max_length=40,
        description="Only 'browser_local' exists in v1 (CA-11)",
    )
    context_window: int | None = Field(
        default=None,
        ge=1,
        description="Context tokens. If omitted, the model's value is used",
    )
    overlap_pages: int = Field(
        default=1,
        description="Overlap pages. Must be less than the derived block size",
    )
    temperature: float = Field(
        default=0.10,
        description="Generation temperature, from 0 to the configured maximum",
    )
    chunk_size_pages: int | None = Field(
        default=None,
        ge=1,
        description=(
            "Accepted and IGNORED: chunk size is derived from the model's "
            "context window (CA-02, CE-01)"
        ),
    )

    model_config = ConfigDict(extra="forbid")

    def to_command(self) -> SaveEngineConfigurationCommand:
        """Map the request to the use-case command."""
        return SaveEngineConfigurationCommand(
            scope=self.scope,
            model=self.model,
            execution_mode=self.execution_mode,
            context_window=self.context_window,
            overlap_pages=self.overlap_pages,
            temperature=self.temperature,
            chunk_size_pages=self.chunk_size_pages,
        )
