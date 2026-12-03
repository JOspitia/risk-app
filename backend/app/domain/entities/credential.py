"""Domain entity representing a session credential.

It contains the identity established by a **verified** token: the user, the
session it represents, and its expiration. It is not the token; the token is a
secret and never enters the application.

The backend does not issue tokens (ADR-05). This entity exists because signing
out requires the `session_id` (the revocation key, ADR-31), and the audit
context needs to identify the caller.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class SessionCredential:
    """Identity established by a verified token."""

    user_id: UUID
    session_id: str
    expires_at: datetime
    email: str | None = None
