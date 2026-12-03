"""Browser model catalog: the closed list validated by the backend.

The catalog **lives in the backend**, not the browser, for two reasons:

1. The backend validates models when saving (SP-02: an unknown model returns
   422) and **calculates chunk size**: the calculation needs the model's context
   window, which is defined here.
2. The browser **requests and displays it**: each device can run a different
   model list, which is compared with its detected capabilities (WebGPU). The
   browser suggests; the backend validates.

The data source is section 5.4 of `docs/PRODUCT-CONTEXT.md`. These are not two lists:
the same models appear in both places.

**A model removed from the catalog can no longer be saved, but remains
readable** (SP-08). The catalog is therefore more than an allowlist: it is the
source of truth for each model's status. A saved configuration using a retired
model remains readable and is marked `no_disponible`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class EngineModel:
    """A browser model and the metadata needed to make decisions about it."""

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


# Context window for the precompiled WebLLM models: 4096 tokens.
VENTANA_DE_CONTEXTO_MODELOS = 4096

# Catalog ordered by increasing VRAM. Source:
# `docs/PRODUCT-CONTEXT.md`, section 5.4 (verified on 2026-11-27).
CATALOGO_MODELOS: tuple[EngineModel, ...] = (
    EngineModel(
        key="gemma3-1b-it-q4f16_1-MLC",
        name="Gemma 3 1B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=711,
        requiere_shader_f16=False,
        modo_thinking=False,
        recomendado_extraccion=False,
            nota="The lightest model with useful capability",
    ),
    EngineModel(
        key="Llama-3.2-1B-Instruct-q4f16_1-MLC",
        name="Llama 3.2 1B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=879,
        requiere_shader_f16=False,
        modo_thinking=False,
        recomendado_extraccion=False,
            nota="For devices with very little VRAM",
    ),
    EngineModel(
        key="Qwen3-0.6B-q4f16_1-MLC",
        name="Qwen3 0.6B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=1400,
        requiere_shader_f16=False,
        modo_thinking=True,
        recomendado_extraccion=False,
        nota="Thinking mode generates extra tokens; not recommended for strict extraction",
    ),
    EngineModel(
        key="Qwen3.5-0.8B-q4f16_1-MLC",
        name="Qwen3.5 0.8B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=1600,
        requiere_shader_f16=False,
        modo_thinking=True,
        recomendado_extraccion=False,
        nota="Thinking mode generates extra tokens; not recommended for strict extraction",
    ),
    EngineModel(
        key="gemma-2-2b-it-q4f16_1-MLC",
        name="Gemma 2 2B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=1900,
        requiere_shader_f16=False,
        modo_thinking=False,
        recomendado_extraccion=False,
    ),
    EngineModel(
        key="Qwen3-1.7B-q4f16_1-MLC",
        name="Qwen3 1.7B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=2000,
        requiere_shader_f16=False,
        modo_thinking=True,
        recomendado_extraccion=False,
        nota="Thinking mode; not recommended for extraction",
    ),
    EngineModel(
        key="Llama-3.2-3B-Instruct-q4f16_1-MLC",
        name="Llama 3.2 3B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=2200,
        requiere_shader_f16=False,
        modo_thinking=False,
        recomendado_extraccion=True,
        nota="Good balance between capability and VRAM",
    ),
    EngineModel(
        key="gemma-4-E2B-it-q4f16_1-MLC",
        name="Gemma 4 E2B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=3300,
        requiere_shader_f16=True,
        modo_thinking=False,
        recomendado_extraccion=False,
        nota="Requiere shader-f16",
    ),
    EngineModel(
        key="Phi-4-mini-instruct-q4f16_1-MLC",
        name="Phi-4 mini",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=3400,
        requiere_shader_f16=False,
        modo_thinking=False,
        recomendado_extraccion=True,
        nota="Strong at structured extraction",
    ),
    EngineModel(
        key="Qwen3-4B-q4f16_1-MLC",
        name="Qwen3 4B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=3400,
        requiere_shader_f16=False,
        modo_thinking=True,
        recomendado_extraccion=False,
        nota="Thinking mode increases latency",
    ),
    EngineModel(
        key="deepseek-chat",
        name="DeepSeek Chat (cloud test)",
        ventana_contexto=65536,
        vram_estimada_mb=0,
        requiere_shader_f16=False,
        modo_thinking=False,
        recomendado_extraccion=False,
        nota="Cloud provider: document text is sent to DeepSeek. For local testing only.",
        proveedor="deepseek",
    ),
)

# System default model: the strongest option for structured extraction. It is
# used when no configuration has been saved (SP-07).
MODELO_POR_DEFECTO = "Phi-4-mini-instruct-q4f16_1-MLC"

# Model suggested by the system: the best balance between capability and VRAM.
# It fits on more devices and is suggested by the browser after detecting
# device capabilities (CA-06).
MODELO_SUGERIDO = "Llama-3.2-3B-Instruct-q4f16_1-MLC"


def find_model(key: str) -> EngineModel | None:
    """Return the model with this key, or `None` if it is not in the catalog.

    `None` has two distinct meanings, though the distinction does not affect
    this lookup:

    - **Never existed** (or the client sent an arbitrary value): saving returns
      422 (SP-02).
    - **Existed and was retired**: saving also returns 422 (SP-08), but the
      existing configuration remains readable and is marked `no_disponible`.

    The backend cannot distinguish these cases and does not need to: neither
    model can be saved.
    """
    for modelo in CATALOGO_MODELOS:
        if modelo.key == key:
            return modelo
    return None


def modelos_del_catalogo(
    claves_permitidas: Sequence[str] | None = None,
) -> tuple[EngineModel, ...]:
    """Return the current catalog.

    `claves_permitidas` filters the catalog using `MODELOS_DISPONIBLES`, the
    environment variable that restricts available models on constrained
    deployments. `None` means no filtering: return every catalog model.
    """
    activos = tuple(modelo for modelo in CATALOGO_MODELOS if modelo.status == "activo")
    if claves_permitidas is None:
        return activos
    permitidas = frozenset(claves_permitidas)
    return tuple(modelo for modelo in activos if modelo.key in permitidas)
