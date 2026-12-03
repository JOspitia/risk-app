"""Supabase output adapter for session revocation.

Revocation is requested from Postgres through an RPC. Session ownership is
checked **inside the function**, in the same transaction, not in Python
(`SKILL.md` 6.1).

Revocation records are **append-only**: a row is never deleted to "unrevoke" a
session. Records expire with the token (`SKILL.md` 5.3).
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.columns import REVOKED_SESSION_COLUMNS

# Postgres function that records revocation and checks session ownership.
FUNCION_REVOCAR_SESION = "revoke_session"


class RevokedSessionRepositorySupabase:
    """Implement session revocation over PostgREST."""

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def is_revoked(self, session_id: str) -> bool:
        """Return whether the revocation is still active.

        The database filters by `expires_at`: revocation expires with the token,
        and comparing dates in Python would make the backend clock part of the
        decision.
        """
        ahora = datetime.now(UTC).isoformat()
        rows = await self._cliente.seleccionar(
            "revoked_sessions",
            REVOKED_SESSION_COLUMNS,
            {"session_id": f"eq.{session_id}", "expires_at": f"gt.{ahora}"},
            limite=1,
        )
        return bool(rows)

    async def revoke(
        self,
        session_id: str,
        user_id: UUID,
        expires_at: datetime,
    ) -> None:
        """Record the revocation.

        `user_id` is not sent; the function uses `auth.uid()`, the authenticated
        user for the request. Passing it as a parameter could allow revoking
        another user's session.
        """
        await self._cliente.llamar_rpc(
            FUNCION_REVOCAR_SESION,
            {
                "p_session_id": session_id,
                "p_expires_at": expires_at.astimezone(UTC).isoformat(),
            },
        )
