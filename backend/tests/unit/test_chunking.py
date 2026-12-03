import json
from pathlib import Path

import pytest

from app.domain.errors import (
    DomainValidationError,
    InsufficientContextWindowError,
    InvalidOverlapError,
)
from app.domain.services.chunking import page_ranges

pytestmark = pytest.mark.unit

CASES = json.loads(
    (Path(__file__).parents[3] / "shared" / "chunking-cases.json").read_text(encoding="utf-8"),
)


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["name"])
def test_ranges_match_golden_cases(case: dict[str, object]) -> None:
    ranges = page_ranges(
        int(case["total_pages"]),
        int(case["pages_per_chunk"]),
        int(case["overlap"]),
    )
    assert [list(page_range) for page_range in ranges] == case["ranges"]


@pytest.mark.parametrize(
    ("pages", "chunk", "overlap", "expected_error"),
    [
        (0, 3, 1, DomainValidationError),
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
    with pytest.raises(InsufficientContextWindowError) as exception:
        page_ranges(2, 0, 0)

    assert exception.value.http_status == 422
    assert exception.value.code == "insufficient_context_window"
