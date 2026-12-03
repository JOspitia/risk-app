"""DTOs for AI engine configuration.

Use cases **return DTOs, not entities**: the HTTP resource decides which
fields are exposed, and the domain knows nothing about JSON (`SKILL.md` 1.5
and 1.8).

Tres DTOs:

1. `ConfiguracionMotorDTO`: the **effective** configuration, with the source
   of each value (CA-01).
2. `EngineModelDTO`: a catalog model with the information the browser needs
   to decide whether the device can run it.
3. `GuardarConfiguracionMotorCommand`: the configuration requested by the client.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EngineModelDTO:
    """A catalog model as seen by the browser."""

    key: str
    name: str
    ventana_contexto: int
    vram_estimada_mb: int
    requiere_shader_f16: bool
    modo_thinking: bool
    recomendado_extraccion: bool
    nota: str | None = None
    proveedor: str = "webllm"
    status: str = "activo"


@dataclass(frozen=True)
class ConfiguracionMotorDTO:
    """The effective engine configuration.

    `origen_modelo` identifies the source: `usuario`, `organizacion`, or
    `default` (CA-01, SP-07). `modelo_disponible` is False when the saved model
    is no longer in the catalog: the configuration **can still be read**, but
    it cannot be saved again (SP-08).
    """

    modelo: str
    origen_modelo: str
    modo_ejecucion: str
    ventana_contexto: int
    tamano_chunk_paginas: int
    tamano_chunk_paginas_calculado: bool
    overlap_paginas: int
    temperatura: float
    modelo_disponible: bool
    modelo_sugerido: str
    puede_usar_sugerido: bool


@dataclass(frozen=True)
class GuardarConfiguracionMotorCommand:
    """Configuration requested by the client.

    `ambito` determines whether to save a personal preference or organization
    policy. The permission determines whether it is allowed: the client
    requests the scope, and the permission grants it (CE-04).

    The client may send `tamano_chunk_paginas`, but it is **ignored**: the
    saved value is derived from the context window (CA-02, CE-01).
    """

    scope: str
    modelo: str
    modo_ejecucion: str
    ventana_contexto: int | None
    overlap_paginas: int
    temperatura: float
    tamano_chunk_paginas: int | None = None
