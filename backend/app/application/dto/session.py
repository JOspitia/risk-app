"""Output DTOs for sessions and credential changes."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class SessionSignOutDTO:
    """Confirmation that the session was revoked."""

    session_id: str
    revoked: bool


@dataclass(frozen=True)
class PasswordChangeConfirmationDTO:
    """Confirmation that the credential change was recorded.

    `user_id` is the actor's: the credential that changed is their own, and the
    flag that was cleared belongs to their row.
    """

    user_id: UUID
    confirmed: bool
