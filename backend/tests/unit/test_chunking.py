import json
from pathlib import Path

import pytest

from app.domain.errors import (
    InsufficientContextWindowError,
    InvalidOverlapError,
    ValidationError,
)
from app.domain.services.chunking import page_ranges

pytestmark = pytest.mark.unit

CASOS = json.loads(
    (Path(__file__).parents[3] / "shared" / "chunking-casos.json").read_text(encoding="utf-8"),
)


@pytest.mark.parametrize("caso", CASOS, ids=lambda caso: caso["nombre"])
def test_ranges_match_golden_cases(caso: dict[str, object]) -> None:
    rangos = page_ranges(
        int(caso["total_paginas"]),
        int(caso["paginas_por_bloque"]),
        int(caso["solapamiento"]),
    )
    assert [list(rango) for rango in rangos] == caso["rangos"]


@pytest.mark.parametrize(
    ("pages", "chunk", "overlap", "expected_error"),
    [
        (0, 3, 1, ValidationError),
        (2, 0, 0, InsufficientContextWindowError),
        (4, 3, 3, InvalidOverlapError),
        (4, 3, -1, InvalidOverlapError),
    ],
)
def test_rejects_impossible_configuration(
    pages: int,
    chunk: int,
    overlap: int,
    expected_error: type[Exception],
) -> None:
    """Each impossible configuration has its own domain error (EC-05)."""
    with pytest.raises(expected_error):
        page_ranges(pages, chunk, overlap)


def test_insufficient_context_window_error_is_422() -> None:
    """EC-05: this is a configuration error, not a formatting error."""
    with pytest.raises(InsufficientContextWindowError) as excepcion:
        page_ranges(2, 0, 0)

    assert excepcion.value.http_status == 422
    assert excepcion.value.code == "insufficient_context_window"
