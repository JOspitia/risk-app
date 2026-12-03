"""Use case for confirming a password change.

**This use case does not change the password.** Supabase Auth owns credentials
(ADR-05): the frontend changes it with `supabase.auth.updateUser` and then
**confirms** it here. The backend never sees, verifies, or stores the password;
hashing and session storage are outside this project (HU-01, section 2).

It performs the operations that only the backend can perform for the user:

1. **Clear `profiles.must_change_password`** for the authenticated user.
   Otherwise, the flag would keep asking the user to change the credential
   after it had already been changed.
2. **Record the event in the audit log**, including the actor.

The write order matches `SignOut`: first perform the operation that protects
the user (clear the flag), then write the audit event. If audit logging fails,
the flag is already cleared and the error is returned to the client; a
completed confirmation is never hidden.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.audit.context import AuditContext
from app.application.dto.session import PasswordChangeConfirmationDTO
from app.domain.entities.audit import AuditEvent
from app.domain.entities.credential import SessionCredential
from app.domain.ports.audit import AuditRepository
from app.domain.ports.profiles import ProfileRepository

PASSWORD_CHANGE_CONFIRMED_ACTION = "profile.password_change_confirmed"


@dataclass(frozen=True)
class ConfirmPasswordChange:
    """Confirm the actor's password change and record the event in the audit log."""

    profiles: ProfileRepository
    audit: AuditRepository

    async def execute(
        self,
        credential: SessionCredential,
        ctx: AuditContext,
    ) -> PasswordChangeConfirmationDTO:
        await self.profiles.confirm_password_change(credential.user_id)

        await self.audit.record(
            AuditEvent(
                actor=ctx.name or credential.email or str(credential.user_id),
                action=ctx.action or PASSWORD_CHANGE_CONFIRMED_ACTION,
                entity="profile",
                user_id=credential.user_id,
                organization_id=ctx.organization_id,
                details={"must_change_password": False},
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )

        return PasswordChangeConfirmationDTO(user_id=credential.user_id, confirmed=True)
