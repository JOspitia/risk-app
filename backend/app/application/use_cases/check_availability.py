"""Use case for checking service availability.

This is the use case for `GET /ready`, the **availability probe**: it reports
whether the service can receive traffic now.

It is intentionally separate from `GET /health`; that separation is the most
important design decision behind this router:

- `/health` is the **liveness probe**: it checks the process, not the database.
  The container `HEALTHCHECK` uses it and only checks the exit code, so if it
  depended on Supabase, a database outage would repeatedly restart a healthy
  FastAPI container.
- `/ready` is the **readiness probe**: it checks the database. If Supabase does
  not respond, or the schema has not been applied yet, it returns 503 so the
  orchestrator stops routing traffic instead of restarting processes.

The use case **does not know about HTTP**: it makes the decision, and the input
adapter maps the 503 to the response envelope.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.dto.health import DisponibilidadDTO
from app.domain.errors import ServiceUnavailableError
from app.domain.ports.health import HealthRepository


@dataclass(frozen=True)
class CheckAvailability:
    """Check the schema status and determine whether the service is available."""

    health: HealthRepository

    async def execute(self) -> DisponibilidadDTO:
        status = await self.health.get_status()
        if status is None:
            # The database is unavailable, or the view does not exist yet.
            raise ServiceUnavailableError()

        if status.roles_cargados <= 0:
            # The view exists, but the schema has not been applied. Without the
            # role-permission matrix, there are no permissions to resolve.
            raise ServiceUnavailableError()

        return DisponibilidadDTO(
            status="ok",
            roles_cargados=status.roles_cargados,
            permisos_cargados=status.permisos_cargados,
        )

