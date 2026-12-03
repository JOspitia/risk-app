"""Supabase output adapter for schema health status.

Reads the public view `public.health`, which counts loaded roles and
permissions. Migration 013 creates the view.

**The request uses the user's credential, never the service key.** The view
contains no personal data, so it is readable by `anon` and `authenticated`
and the probe needs no service privileges. With the service key, RLS would be
bypassed and the probe would misrepresent what the server can actually see.

The adapter maps the three reasons for an unavailable status to one response
(`None`):

1. **Supabase is unavailable.** This is a network failure, not a business error.
2. **The view does not exist yet.** The schema is unapplied; PostgREST returns
   404 with code `PGRST205`.
3. **The request role cannot read the view.** This is a deployment permission
   issue, not a schema issue.

The exact reason is **not sent to the client** because the probe is public;
it is recorded in the log for diagnosis.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.columns import HEALTH_COLUMNS
from app.domain.entities.health import HealthStatus
from app.domain.errors import (
    ForbiddenError,
    NotFoundError,
    UnauthenticatedError,
)

logger = logging.getLogger(__name__)

# The public view that counts the schema catalog.
HEALTH_VIEW = "health"

# The health probe must not wait indefinitely for the database: it must still
# respond when the database is unavailable. Two seconds is the maximum.
HEALTH_TIMEOUT = 2.0


class SupabaseHealthRepository:
    """Implements the health port through PostgREST."""

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def get_status(self) -> HealthStatus | None:
        """Return the schema status, or `None` if it could not be determined."""
        try:
            rows = await self._cliente.seleccionar(
                HEALTH_VIEW,
                HEALTH_COLUMNS,
                {},
                limite=1,
                timeout=HEALTH_TIMEOUT,
            )
        except (httpx.HTTPError, NotFoundError, ForbiddenError, UnauthenticatedError) as exc:
            logger.warning("The readiness probe could not read the view: %s", exc)
            return None

        if not rows:
            logger.warning("The readiness probe received no rows from the view")
            return None

        return _map_health_status(rows[0])


def _map_health_status(row: dict[str, Any]) -> HealthStatus:
    """Map a `public.health` row to the domain entity."""
    return HealthStatus(
        roles_cargados=int(row.get("roles_loaded") or 0),
        permisos_cargados=int(row.get("permissions_loaded") or 0),
    )


