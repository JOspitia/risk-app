"""Output port for revoked sessions.

Signing out must take effect **immediately**: a JWT is stateless, so verifying
its signature, `exp`, `aud`, and `iss` does not detect that the session ended.
The revocation record detects it (ADR-31).
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID


class RevokedSessionRepository(Protocol):
    """Query and record revoked sessions."""

    async def is_revoked(self, session_id: str) -> bool:
        """Return whether the session is revoked and the revocation is active.

        Revocation expires with the token: after `expires_at`, the row no longer
        matters and the token is invalid as well.
        """
        ...

    async def revoke(
        self,
        session_id: str,
        user_id: UUID,
        expires_at: datetime,
    ) -> None:
        """Record session revocation.

        Raises `SessionNotRevocableError` if the session does not belong to the
        authenticated user. The database enforces this; the adapter does not
        decide policy.
        """
        ...
