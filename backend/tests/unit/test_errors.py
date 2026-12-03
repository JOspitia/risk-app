"""Tests for domain errors.

Each error carries its own HTTP semantics. If an error loses its status code,
the global handler degrades every business error to 500 without notice. That is
why each exact status code is asserted.
"""

from __future__ import annotations

import pytest

from app.domain.errors import (
    ConflictError,
    DomainError,
    DomainValidationError,
    DuplicateRoleError,
    ForbiddenError,
    NotFoundError,
    ProfileNotFoundError,
    SessionNotRevocableError,
    SystemRoleError,
    UnauthenticatedError,
    UnexpectedError,
)

pytestmark = pytest.mark.unit


class TestHttpSemantics:
    """The `SKILL.md` 1.10 mapping, error by error."""

    @pytest.mark.parametrize(
        ("error", "expected_status"),
        [
            (DomainValidationError(), 400),
            (UnauthenticatedError(), 401),
            (ForbiddenError(), 403),
            (ProfileNotFoundError(), 403),
            (SessionNotRevocableError(), 403),
            (NotFoundError(), 404),
            (ConflictError(), 409),
            (DuplicateRoleError(), 409),
            (SystemRoleError(), 422),
            (UnexpectedError(), 500),
        ],
    )
    def test_status_code_is_expected(
        self,
        error: DomainError,
        expected_status: int,
    ) -> None:
        assert error.http_status == expected_status

    def test_machine_readable_code_is_expected(self) -> None:
        assert UnauthenticatedError().code == "unauthenticated"
        assert ProfileNotFoundError().code == "profile_not_found"
        assert ForbiddenError().code == "forbidden"
        assert DomainValidationError().code == "validation_error"
        assert ConflictError().code == "conflict"
        assert DuplicateRoleError().code == "duplicate_role"
        assert SystemRoleError().code == "system_role"
        assert UnexpectedError().code == "unexpected_error"

    def test_all_inherit_from_base_error(self) -> None:
        for error in (
            DomainValidationError(),
            UnauthenticatedError(),
            ForbiddenError(),
            ProfileNotFoundError(),
            NotFoundError(),
            ConflictError(),
            UnexpectedError(),
        ):
            assert isinstance(error, DomainError)


class TestMessage:
    """The message is for people; the code is for machines."""

    def test_default_message_is_not_empty(self) -> None:
        assert UnauthenticatedError().message

    def test_custom_message_replaces_default(self) -> None:
        error = UnauthenticatedError("The token has expired")
        assert error.message == "The token has expired"
        assert str(error) == "The token has expired"

    def test_unexpected_error_preserves_original_detail(self) -> None:
        """The detail is not sent to the client, but remains available for debugging."""
        error = UnexpectedError(detail="integrity constraint violation")
        assert error.detail == "integrity constraint violation"
