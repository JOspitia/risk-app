"""Tests for the audit context.

The context is what travels inward: use cases never see the token. An
anonymous context is not an error; it is what a request without credentials
sees, and the protected route decides what to do with it.
"""

from __future__ import annotations

from uuid import UUID

import pytest

from app.application.audit.context import AuditContext

pytestmark = pytest.mark.unit

USER_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZATION_ID = UUID("c41a0000-0000-4000-8000-000000000001")


class TestAnonymousContext:
    """Without credentials, the context exists but identifies no one."""

    def test_is_empty(self) -> None:
        context = AuditContext()
        assert context.user_id is None
        assert context.session_id is None
        assert context.role is None
        assert context.organization_id is None

    def test_is_recognized_as_anonymous(self) -> None:
        assert AuditContext().is_anonymous is True


class TestIdentifiedContext:
    """With valid credentials, the context carries all seven fields."""

    def test_carries_actor_data(self) -> None:
        context = AuditContext(
            user_id=USER_ID,
            name="Ana Restrepo Duque",
            session_id="e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd",
            role="analyst",
            organization_id=ORGANIZATION_ID,
            action="session.signed_out",
            ip="127.0.0.1",
        )
        assert context.user_id == USER_ID
        assert context.name == "Ana Restrepo Duque"
        assert context.session_id == "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd"
        assert context.role == "analyst"
        assert context.organization_id == ORGANIZATION_ID
        assert context.action == "session.signed_out"
        assert context.ip == "127.0.0.1"

    def test_is_not_recognized_as_anonymous(self) -> None:
        assert AuditContext(user_id=USER_ID).is_anonymous is False

    def test_is_immutable(self) -> None:
        """The context is passed around, not modified in place."""
        context = AuditContext(user_id=USER_ID)
        with pytest.raises(AttributeError):
            context.user_id = ORGANIZATION_ID  # type: ignore[misc]
