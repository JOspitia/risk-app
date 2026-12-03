"""DTOs for AI engine configuration.

Use cases **return DTOs, not entities**: the HTTP resource decides which
fields are exposed, and the domain knows nothing about JSON (`SKILL.md` 1.5
and 1.8).

Three DTOs:

1. `EngineConfigurationDTO`: the **effective** configuration, with the source
   of each value (CA-01).
2. `EngineModelDTO`: a catalog model with the information the browser needs
   to decide whether the device can run it.
3. `SaveEngineConfigurationCommand`: the configuration requested by the client.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EngineModelDTO:
    """A catalog model as seen by the browser."""

    key: str
    name: str
    context_window: int
    estimated_vram_mb: int
    requires_shader_f16: bool
    thinking_mode: bool
    recommended_for_extraction: bool
    note: str | None = None
    provider: str = "webllm"
    status: str = "active"


@dataclass(frozen=True)
class EngineConfigurationDTO:
    """The effective engine configuration.

    `model_source` identifies the source: `user`, `organization`, or
    `default` (CA-01, SP-07). `model_available` is False when the saved model
    is no longer in the catalog: the configuration **can still be read**, but
    it cannot be saved again (SP-08).
    """

    model: str
    model_source: str
    execution_mode: str
    context_window: int
    chunk_size_pages: int
    chunk_size_pages_derived: bool
    overlap_pages: int
    temperature: float
    model_available: bool
    suggested_model: str
    can_use_suggested: bool


@dataclass(frozen=True)
class SaveEngineConfigurationCommand:
    """Configuration requested by the client.

    `scope` determines whether to save a personal preference or organization
    policy. The permission determines whether it is allowed: the client
    requests the scope, and the permission grants it (CE-04).

    The client may send `chunk_size_pages`, but it is **ignored**: the
    saved value is derived from the context window (CA-02, CE-01).
    """

    scope: str
    model: str
    execution_mode: str
    context_window: int | None
    overlap_pages: int
    temperature: float
    chunk_size_pages: int | None = None
