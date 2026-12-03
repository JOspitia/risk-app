"""Tests for the `ConfirmPasswordChange` use case.

This use case **does not change the password**: Supabase Auth owns credentials
(ADR-05), and the frontend changes it with `supabase.auth.updateUser`. The
backend clears `profiles.must_change_password` and records the event.

These tests verify the use-case **contract**: it clears the authenticated
user's flag, records the event, and does not wrap errors.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from app.application.audit.context import AuditContext
from app.application.use_cases.change_password import (
    PASSWORD_CHANGE_CONFIRMED_ACTION,
    ConfirmPasswordChange,
)
from app.domain.entities.audit import AuditEvent
from app.domain.entities.credential import SessionCredential
from app.domain.errors import ForbiddenError

pytestmark = pytest.mark.unit

USER_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZATION_ID = UUID("c41a0000-0000-4000-8000-000000000001")
SESSION_ID = "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd"


class InMemoryProfileRepository:
    """In-memory implementation of the profile port."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.confirmations: list[UUID] = []

    async def get(self, user_id: UUID) -> None:
        return None

    async def current_membership(self, user_id: UUID) -> None:
        return None

    async def confirm_password_change(self, user_id: UUID) -> None:
        if self.error is not None:
            raise self.error
        self.confirmations.append(user_id)


class InMemoryAuditRepository:
    """In-memory implementation of the audit port."""

    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    async def record(self, event: AuditEvent) -> None:
        self.events.append(event)


def _credential() -> SessionCredential:
    return SessionCredential(
        user_id=USER_ID,
        session_id=SESSION_ID,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        email="ana@example.co",
    )


def _context() -> AuditContext:
    return AuditContext(
        user_id=USER_ID,
        name="Ana Restrepo Duque",
        session_id=SESSION_ID,
        role="analyst",
        organization_id=ORGANIZATION_ID,
        ip="127.0.0.1",
    )


class TestConfirmation:
    """Clear the flag on the authenticated user's row."""

    async def test_clears_the_authenticated_users_flag(self) -> None:
        profiles = InMemoryProfileRepository()
        use_case = ConfirmPasswordChange(profiles=profiles, audit=InMemoryAuditRepository())
        await use_case.execute(_credential(), _context())
        assert profiles.confirmations == [USER_ID]

    async def test_returns_the_confirmation_dto(self) -> None:
        use_case = ConfirmPasswordChange(
            profiles=InMemoryProfileRepository(),
            audit=InMemoryAuditRepository(),
        )
        result = await use_case.execute(_credential(), _context())
        assert result.user_id == USER_ID
        assert result.confirmed is True


class TestAudit:
    """Record the event and actor in the audit log."""

    async def test_records_the_event(self) -> None:
        audit = InMemoryAuditRepository()
        use_case = ConfirmPasswordChange(profiles=InMemoryProfileRepository(), audit=audit)
        await use_case.execute(_credential(), _context())
        assert len(audit.events) == 1
        event = audit.events[0]
        assert event.action == PASSWORD_CHANGE_CONFIRMED_ACTION
        assert event.user_id == USER_ID
        assert event.organization_id == ORGANIZATION_ID
        assert event.ip == "127.0.0.1"

    async def test_actor_comes_from_the_context_name(self) -> None:
        audit = InMemoryAuditRepository()
        use_case = ConfirmPasswordChange(profiles=InMemoryProfileRepository(), audit=audit)
        await use_case.execute(_credential(), _context())
        assert audit.events[0].actor == "Ana Restrepo Duque"


class TestErrors:
    """Domain errors must not be wrapped."""

    async def test_database_error_propagates_without_wrapping(self) -> None:
        """Wrapping the error would turn 403 into 500."""
        profiles = InMemoryProfileRepository(error=ForbiddenError())
        use_case = ConfirmPasswordChange(profiles=profiles, audit=InMemoryAuditRepository())
        with pytest.raises(ForbiddenError) as error:
            await use_case.execute(_credential(), _context())
        assert error.value.http_status == 403

    async def test_audit_is_not_written_when_confirmation_fails(self) -> None:
        """Confirmation happens first; if it fails, do not report success."""
        audit = InMemoryAuditRepository()
        profiles = InMemoryProfileRepository(error=ForbiddenError())
        use_case = ConfirmPasswordChange(profiles=profiles, audit=audit)
        with pytest.raises(ForbiddenError):
            await use_case.execute(_credential(), _context())
        assert audit.events == []
