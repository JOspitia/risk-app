"""Tests for the `SignOut` use case.

Signing out must take effect immediately (ADR-31): the token must stop working
on the next request, without waiting for its natural expiration.

These tests verify the use-case **contract**: what it revokes, what it records,
and that it does not wrap errors.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from app.application.audit.context import AuditContext
from app.application.use_cases.sign_out import SESSION_SIGNED_OUT_ACTION, SignOut
from app.domain.entities.audit import AuditEvent
from app.domain.entities.credential import SessionCredential
from app.domain.errors import SessionNotRevocableError

pytestmark = pytest.mark.unit

USER_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZATION_ID = UUID("c41a0000-0000-4000-8000-000000000001")
SESSION_ID = "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd"


class InMemorySessionRepository:
    """In-memory implementation of the session-revocation port."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.revocations: list[tuple[str, UUID, datetime]] = []

    async def is_revoked(self, session_id: str) -> bool:
        return False

    async def revoke(self, session_id: str, user_id: UUID, expires_at: datetime) -> None:
        if self.error is not None:
            raise self.error
        self.revocations.append((session_id, user_id, expires_at))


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


class TestRevocation:
    """Revoke the session identified by the token, including its expiration."""

    async def test_revokes_the_token_session(self) -> None:
        sessions = InMemorySessionRepository()
        use_case = SignOut(sessions=sessions, audit=InMemoryAuditRepository())
        await use_case.execute(_credential(), _context())
        assert len(sessions.revocations) == 1
        session_id, user_id, _ = sessions.revocations[0]
        assert session_id == SESSION_ID
        assert user_id == USER_ID

    async def test_revocation_expires_with_the_token(self) -> None:
        """Revocation expires with the token, so its `exp` is recorded."""
        sessions = InMemorySessionRepository()
        credential = _credential()
        use_case = SignOut(sessions=sessions, audit=InMemoryAuditRepository())
        await use_case.execute(credential, _context())
        _, _, expires_at = sessions.revocations[0]
        assert expires_at == credential.expires_at

    async def test_returns_the_sign_out_dto(self) -> None:
        use_case = SignOut(sessions=InMemorySessionRepository(), audit=InMemoryAuditRepository())
        result = await use_case.execute(_credential(), _context())
        assert result.session_id == SESSION_ID
        assert result.revoked is True


class TestAudit:
    """Record the event and actor in the audit log."""

    async def test_records_the_event(self) -> None:
        audit = InMemoryAuditRepository()
        use_case = SignOut(sessions=InMemorySessionRepository(), audit=audit)
        await use_case.execute(_credential(), _context())
        assert len(audit.events) == 1
        event = audit.events[0]
        assert event.action == SESSION_SIGNED_OUT_ACTION
        assert event.user_id == USER_ID
        assert event.organization_id == ORGANIZATION_ID
        assert event.ip == "127.0.0.1"
        assert event.details == {"session_id": SESSION_ID}

    async def test_actor_comes_from_the_context_name(self) -> None:
        audit = InMemoryAuditRepository()
        use_case = SignOut(sessions=InMemorySessionRepository(), audit=audit)
        await use_case.execute(_credential(), _context())
        assert audit.events[0].actor == "Ana Restrepo Duque"


class TestErrors:
    """Domain errors must not be wrapped."""

    async def test_database_error_propagates_without_wrapping(self) -> None:
        """Wrapping the error would turn 403 into 500."""
        sessions = InMemorySessionRepository(error=SessionNotRevocableError())
        use_case = SignOut(sessions=sessions, audit=InMemoryAuditRepository())
        with pytest.raises(SessionNotRevocableError) as error:
            await use_case.execute(_credential(), _context())
        assert error.value.http_status == 403

    async def test_audit_is_not_written_when_revocation_fails(self) -> None:
        """Revocation happens first; if it fails, do not report sign-out."""
        audit = InMemoryAuditRepository()
        sessions = InMemorySessionRepository(error=SessionNotRevocableError())
        use_case = SignOut(sessions=sessions, audit=audit)
        with pytest.raises(SessionNotRevocableError):
            await use_case.execute(_credential(), _context())
        assert audit.events == []
