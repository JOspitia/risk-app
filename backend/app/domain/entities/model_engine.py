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
model remains readable and is marked as unavailable.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class EngineModel:
    """A browser model and the metadata needed to make decisions about it."""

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


# Context window for the precompiled WebLLM models: 4096 tokens.
MODELS_CONTEXT_WINDOW = 4096

# Catalog ordered by increasing VRAM. Source:
# `docs/PRODUCT-CONTEXT.md`, section 5.4 (verified on 2026-11-27).
MODEL_CATALOG: tuple[EngineModel, ...] = (
    EngineModel(
        key="gemma3-1b-it-q4f16_1-MLC",
        name="Gemma 3 1B",
        context_window=MODELS_CONTEXT_WINDOW,
        estimated_vram_mb=711,
        requires_shader_f16=False,
        thinking_mode=False,
        recommended_for_extraction=False,
        note="The lightest model with useful capability",
    ),
    EngineModel(
        key="Llama-3.2-1B-Instruct-q4f16_1-MLC",
        name="Llama 3.2 1B",
        context_window=MODELS_CONTEXT_WINDOW,
        estimated_vram_mb=879,
        requires_shader_f16=False,
        thinking_mode=False,
        recommended_for_extraction=False,
        note="For devices with very little VRAM",
    ),
    EngineModel(
        key="Qwen3-0.6B-q4f16_1-MLC",
        name="Qwen3 0.6B",
        context_window=MODELS_CONTEXT_WINDOW,
        estimated_vram_mb=1400,
        requires_shader_f16=False,
        thinking_mode=True,
        recommended_for_extraction=False,
        note="Thinking mode generates extra tokens; not recommended for strict extraction",
    ),
    EngineModel(
        key="Qwen3.5-0.8B-q4f16_1-MLC",
        name="Qwen3.5 0.8B",
        context_window=MODELS_CONTEXT_WINDOW,
        estimated_vram_mb=1600,
        requires_shader_f16=False,
        thinking_mode=True,
        recommended_for_extraction=False,
        note="Thinking mode generates extra tokens; not recommended for strict extraction",
    ),
    EngineModel(
        key="gemma-2-2b-it-q4f16_1-MLC",
        name="Gemma 2 2B",
        context_window=MODELS_CONTEXT_WINDOW,
        estimated_vram_mb=1900,
        requires_shader_f16=False,
        thinking_mode=False,
        recommended_for_extraction=False,
    ),
    EngineModel(
        key="Qwen3-1.7B-q4f16_1-MLC",
        name="Qwen3 1.7B",
        context_window=MODELS_CONTEXT_WINDOW,
        estimated_vram_mb=2000,
        requires_shader_f16=False,
        thinking_mode=True,
        recommended_for_extraction=False,
        note="Thinking mode; not recommended for extraction",
    ),
    EngineModel(
        key="Llama-3.2-3B-Instruct-q4f16_1-MLC",
        name="Llama 3.2 3B",
        context_window=MODELS_CONTEXT_WINDOW,
        estimated_vram_mb=2200,
        requires_shader_f16=False,
        thinking_mode=False,
        recommended_for_extraction=True,
        note="Good balance between capability and VRAM",
    ),
    EngineModel(
        key="gemma-4-E2B-it-q4f16_1-MLC",
        name="Gemma 4 E2B",
        context_window=MODELS_CONTEXT_WINDOW,
        estimated_vram_mb=3300,
        requires_shader_f16=True,
        thinking_mode=False,
        recommended_for_extraction=False,
        note="Requires shader-f16",
    ),
    EngineModel(
        key="Phi-4-mini-instruct-q4f16_1-MLC",
        name="Phi-4 mini",
        context_window=MODELS_CONTEXT_WINDOW,
        estimated_vram_mb=3400,
        requires_shader_f16=False,
        thinking_mode=False,
        recommended_for_extraction=True,
        note="Strong at structured extraction",
    ),
    EngineModel(
        key="Qwen3-4B-q4f16_1-MLC",
        name="Qwen3 4B",
        context_window=MODELS_CONTEXT_WINDOW,
        estimated_vram_mb=3400,
        requires_shader_f16=False,
        thinking_mode=True,
        recommended_for_extraction=False,
        note="Thinking mode increases latency",
    ),
    EngineModel(
        key="deepseek-chat",
        name="DeepSeek Chat (cloud test)",
        context_window=65536,
        estimated_vram_mb=0,
        requires_shader_f16=False,
        thinking_mode=False,
        recommended_for_extraction=False,
        note="Cloud provider: document text is sent to DeepSeek. For local testing only.",
        provider="deepseek",
    ),
)

# System default model: the strongest option for structured extraction. It is
# used when no configuration has been saved (SP-07).
DEFAULT_MODEL = "Phi-4-mini-instruct-q4f16_1-MLC"

# Model suggested by the system: the best balance between capability and VRAM.
# It fits on more devices and is suggested by the browser after detecting
# device capabilities (CA-06).
SUGGESTED_MODEL = "Llama-3.2-3B-Instruct-q4f16_1-MLC"


def find_model(key: str) -> EngineModel | None:
    """Return the model with this key, or `None` if it is not in the catalog.

    `None` has two distinct meanings, though the distinction does not affect
    this lookup:

    - **Never existed** (or the client sent an arbitrary value): saving returns
      422 (SP-02).
    - **Existed and was retired**: saving also returns 422 (SP-08), but the
      existing configuration remains readable and is marked as unavailable.

    The backend cannot distinguish these cases and does not need to: neither
    model can be saved.
    """
    for model in MODEL_CATALOG:
        if model.key == key:
            return model
    return None


def catalog_models(
    allowed_keys: Sequence[str] | None = None,
) -> tuple[EngineModel, ...]:
    """Return the current catalog.

    `allowed_keys` filters the catalog using `AVAILABLE_MODELS`, the
    environment variable that restricts available models on constrained
    deployments. `None` means no filtering: return every catalog model.
    """
    active_models = tuple(model for model in MODEL_CATALOG if model.status == "active")
    if allowed_keys is None:
        return active_models
    allowed = frozenset(allowed_keys)
    return tuple(model for model in active_models if model.key in allowed)
