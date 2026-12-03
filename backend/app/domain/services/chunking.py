"""Deterministic page-range chunking, shared with TypeScript by contract.

This function is the authority for the expected number of chunks and their
ranges. The backend uses it to verify that every chunk received from the
browser matches the expected range (HU-07 CA-02 and SP-07).

Failures indicate invalid configuration, not a problem with the document:
the team, not the client, chooses the chunk size and overlap (EC-05).
"""

from __future__ import annotations

from app.domain.errors import (
    InsufficientContextWindowError,
    InvalidOverlapError,
    ValidationError,
)


def page_ranges(
    total_pages: int,
    pages_per_chunk: int,
    overlap: int,
) -> list[tuple[int, int]]:
    """Return inclusive, 1-based ranges without gaps and with controlled overlap."""
    if total_pages < 1:
        raise ValidationError("The document must have at least one page")
    if pages_per_chunk < 1:
        raise InsufficientContextWindowError(
            "Chunk size must be positive: the context window cannot fit even "
            "one page per chunk"
        )
    if overlap < 0 or overlap >= pages_per_chunk:
        raise InvalidOverlapError(
            f"Overlap must be between 0 and {pages_per_chunk - 1} pages, "
            "based on the derived chunk size"
        )

    ranges: list[tuple[int, int]] = []
    start = 1
    while start <= total_pages:
        end = min(start + pages_per_chunk - 1, total_pages)
        ranges.append((start, end))
        if end == total_pages:
            break
        start = end - overlap + 1
    return ranges
