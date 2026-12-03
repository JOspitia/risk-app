"""Tests for the `CheckAvailability` use case.

The readiness probe must distinguish three situations that are different to
the operator but reduce to two in code: the database responds and the schema
is applied, or the service is unavailable. The exact reason is not sent to the
client (the route is public), but it must be recorded in the log.
"""

from __future__ import annotations

import pytest

from app.application.use_cases.check_availability import CheckAvailability
from app.domain.entities.health import HealthStatus
from app.domain.errors import ServiceUnavailableError

pytestmark = pytest.mark.unit


class InMemoryHealthRepository:
    """In-memory implementation of the health port."""

    def __init__(self, status: HealthStatus | None) -> None:
        self.status = status
        self.queries = 0

    async def get_status(self) -> HealthStatus | None:
        self.queries += 1
        return self.status


class TestAvailability:
    """The service is available when the database responds and the schema is applied."""

    async def test_returns_availability_dto(self) -> None:
        caso = CheckAvailability(
            health=InMemoryHealthRepository(HealthStatus(roles_cargados=3, permisos_cargados=14)),
        )
        result = await caso.execute()
        assert result.status == "ok"
        assert result.roles_cargados == 3
        assert result.permisos_cargados == 14

    async def test_checks_health_once(self) -> None:
        health = InMemoryHealthRepository(HealthStatus(roles_cargados=3, permisos_cargados=14))
        caso = CheckAvailability(health=health)
        await caso.execute()
        assert health.queries == 1


class TestUnavailable:
    """A database outage produces a 503, not a 500."""

    async def test_database_unavailable_returns_503(self) -> None:
        caso = CheckAvailability(health=InMemoryHealthRepository(None))
        with pytest.raises(ServiceUnavailableError) as excepcion:
            await caso.execute()
        assert excepcion.value.http_status == 503

    async def test_missing_roles_returns_503(self) -> None:
        """The view exists, but the schema is unapplied and no roles are loaded."""
        caso = CheckAvailability(
            health=InMemoryHealthRepository(HealthStatus(roles_cargados=0, permisos_cargados=0)),
        )
        with pytest.raises(ServiceUnavailableError):
            await caso.execute()
