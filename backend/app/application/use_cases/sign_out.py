"""Use case for signing out.

Signing out **invalidates the token immediately**, not at expiration (ADR-31).
Supabase SDK's `signOut()` revokes the refresh token, but the access token
remains cryptographically valid until `exp`. Without a revocation record, the
"immediate 401" requirement would not be met.

The write order is deliberate:

1. **First**, record the revocation. It protects the user and must be saved
   even if audit logging fails afterward.
2. **Then**, write the audit event. If that write fails, the session is already
   revoked and the error is returned to the client; a completed revocation is
   never hidden.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.audit.context import AuditContext
from app.application.dto.session import SessionSignOutDTO
from app.domain.entities.audit import AuditEvent
from app.domain.entities.credential import SessionCredential
from app.domain.ports.audit import AuditRepository
from app.domain.ports.sessions import RevokedSessionRepository

SESSION_SIGNED_OUT_ACTION = "session.signed_out"


@dataclass(frozen=True)
class SignOut:
    """Revoke the actor's session and record the event in the audit log."""

    sessions: RevokedSessionRepository
    audit: AuditRepository

    async def execute(
        self,
        credential: SessionCredential,
        ctx: AuditContext,
    ) -> SessionSignOutDTO:
        await self.sessions.revoke(
            session_id=credential.session_id,
            user_id=credential.user_id,
            expires_at=credential.expires_at,
        )

        await self.audit.record(
            AuditEvent(
                actor=ctx.name or credential.email or str(credential.user_id),
                action=ctx.action or SESSION_SIGNED_OUT_ACTION,
                entity="session",
                user_id=credential.user_id,
                organization_id=ctx.organization_id,
                details={"session_id": credential.session_id},
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )

        return SessionSignOutDTO(session_id=credential.session_id, revoked=True)
