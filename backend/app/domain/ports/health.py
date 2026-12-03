"""Output port for schema health status.

The domain defines this port and the infrastructure (`adapters/supabase`)
implements it. The domain knows nothing about Supabase, views, or tables; it
only knows it can ask whether the schema has been applied.
"""

from __future__ import annotations

from typing import Protocol

from app.domain.entities.health import HealthStatus


class HealthRepository(Protocol):
    """Reads the schema health status."""

    async def get_status(self) -> HealthStatus | None:
        """Return the schema status, or `None` when it cannot be determined.

        `None` covers both reasons for an unavailable status: the database
        does not respond, or the schema has not been applied. The domain does
        not distinguish them because both mean the service is unavailable to
        the user.

        The exact reason is not sent to the client because the probe is
        public; the adapter distinguishes it and records it in the log.
        """
        ...
