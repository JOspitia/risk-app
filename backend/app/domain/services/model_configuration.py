"""Pure model configuration rules: calculation and validation.

These are pure functions: no database, network, or framework. They live in
the domain because they are **business rules**, not database or API details,
and are therefore tested in isolation (`SKILL.md` 13.8).

The central rule is in `SKILL.md` 10.2.3: **chunk size is derived from the
model's context window**, not entered manually. A 10-page chunk does not fit
in a 4K model, and the symptom is not "the chunk is too large": it is that
the model returns garbage (CE-01).
"""

from __future__ import annotations

from app.domain.entities.model_engine import EngineModel
from app.domain.errors import (
    InvalidContextWindowError,
    InvalidOverlapError,
    TemperatureOutOfRangeError,
    UnknownModelError,
)

# Tokens reserved for the instruction, JSON schema, and expected output. This
# estimate is documented in `docs/PRODUCT-CONTEXT.md`, section 5.5.
RESERVED_TOKENS = 1200

# Estimated tokens per page. This is an **estimate** within the 600-900 range,
# to be calibrated with real documents (HU-04, assumption 3; `[PENDING]` measure
# with the reference PDF).
TOKENS_PER_PAGE = 900

# The context window must be at least 2048 tokens; below that, even the
# instruction and its schema do not fit (HU-04 editable parameters).
MIN_CONTEXT_WINDOW = 2048

# Low temperature is used for risk analysis: the model extracts, it does not
# invent (HU-04, assumption 5).
MIN_TEMPERATURE = 0.0


def calculate_pages_per_block(
    context_window: int,
    reserved_tokens: int,
    tokens_per_page: int,
) -> int:
    """Return the number of pages that fit in a context window.

    With a 4096-token window, 1200 reserved tokens, and 900 tokens per page,
    the result is **3 pages per chunk**. This is the system default.

    **This function does not receive `overlap`, by design.** Overlap
    does not change how many pages fit in the window; it changes **how far the
    next chunk advances** (`SKILL.md` 10.2.3).
    """
    available = context_window - reserved_tokens
    if available <= 0:
        raise InvalidContextWindowError(
            f"The {context_window}-token window is too small for the "
            f"instruction and output ({reserved_tokens} reserved tokens)"
        )
    return max(1, available // tokens_per_page)


def validate_model(key: str, catalog: tuple[EngineModel, ...]) -> EngineModel:
    """Return the catalog model, or raise 422 if it is not found (SP-02 and SP-08).

    The model is validated against a **closed list**: it is never interpolated
    into a query or a filename (CE-03).
    """
    for model in catalog:
        if model.key == key:
            return model
    raise UnknownModelError(model_key=key)


def validate_temperature(temperature: float, maximum: float) -> float:
    """Return the temperature if it is within range (SP-04).

    `maximum` sets the upper bound; the lower bound is 0.0 because the
    most conservative temperature extracts without inventing (EC-03).
    """
    if temperature < MIN_TEMPERATURE or temperature > maximum:
        raise TemperatureOutOfRangeError(
            f"Temperature must be between {MIN_TEMPERATURE} and {maximum}"
        )
    return temperature


def validate_context_window(window: int, model: EngineModel) -> int:
    """Return the context window if it is compatible with the model (SP-06).

    The window **belongs to the model**: a 4K model cannot be asked to use a
    200,000-token window. The minimum is 2048 (EC-02).
    """
    if window < MIN_CONTEXT_WINDOW or window > model.context_window:
        raise InvalidContextWindowError(
            f"Context window must be between {MIN_CONTEXT_WINDOW} "
            f"and {model.context_window} tokens, the model's limit "
            f"('{model.key}')"
        )
    return window


def validate_overlap(overlap: int, chunk_size: int) -> int:
    """Return the overlap if the document can be split (SP-05).

    Overlap must be **smaller** than the chunk size: an equal or larger value
    prevents the chunker from advancing and causes a runtime failure. Zero is
    allowed (EC-02).
    """
    if overlap < 0 or overlap >= chunk_size:
        raise InvalidOverlapError(
            f"Overlap must be between 0 and {chunk_size - 1} pages, based on the derived chunk size"
        )
    return overlap
