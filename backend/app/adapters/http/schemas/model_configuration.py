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
    ConfiguracionMotorDTO,
    EngineModelDTO,
    GuardarConfiguracionMotorCommand,
)


class ConfiguracionMotorResource(ApiModel):
    """The effective engine configuration and its source.

    `origen_modelo` identifies the source of each value: `usuario`,
    `organizacion`, or `default` (CA-01, SP-07).
    """

    model: str = Field(description="Engine model currently in use")
    model_source: str = Field(
        description="Model source: user | organization | default"
    )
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
    def from_model(cls, dto: ConfiguracionMotorDTO) -> ConfiguracionMotorResource:
        return cls(
            model=dto.modelo,
            model_source=_scope_to_public(dto.origen_modelo),
            execution_mode={"navegador_local": "browser_local"}.get(
                dto.modo_ejecucion, dto.modo_ejecucion
            ),
            context_window=dto.ventana_contexto,
            chunk_size_pages=dto.tamano_chunk_paginas,
            chunk_size_pages_derived=dto.tamano_chunk_paginas_calculado,
            overlap_pages=dto.overlap_paginas,
            temperature=dto.temperatura,
            model_available=dto.modelo_disponible,
            suggested_model=dto.modelo_sugerido,
            can_use_suggested=dto.puede_usar_sugerido,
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
            context_window=dto.ventana_contexto,
            estimated_vram_mb=dto.vram_estimada_mb,
            requires_shader_f16=dto.requiere_shader_f16,
            thinking_mode=dto.modo_thinking,
            recommended_for_extraction=dto.recomendado_extraccion,
            note=dto.nota,
            provider=dto.proveedor,
            status={"activo": "active", "retirado": "retired"}.get(dto.status, dto.status),
        )


class GuardarConfiguracionMotorRequest(ApiModel):
    """Save engine configuration.

    `ambito` determines whether to save the personal preference or
    organization policy. **The permission determines whether it is allowed**:
    the client requests a scope and the backend grants or denies it (CE-04, SP-01).

    `ventana_contexto`, `temperatura`, and `overlap_paginas` are validated in
    the domain, not here. This preserves the specific error codes recognized
    by the UI (`ventana_de_contexto_invalida`, `temperatura_fuera_de_rango`,
    `solapamiento_invalido`) instead of a generic schema-validation code.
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

    def to_command(self) -> GuardarConfiguracionMotorCommand:
        """Map the request to the use-case command."""
        return GuardarConfiguracionMotorCommand(
            scope={"user": "usuario", "organization": "organizacion"}[self.scope],
            modelo=self.model,
            modo_ejecucion={"browser_local": "navegador_local"}.get(
                self.execution_mode, self.execution_mode
            ),
            ventana_contexto=self.context_window,
            overlap_paginas=self.overlap_pages,
            temperatura=self.temperature,
            tamano_chunk_paginas=self.chunk_size_pages,
        )


def _scope_to_public(scope: str) -> str:
    return {"usuario": "user", "organizacion": "organization"}.get(scope, scope)
