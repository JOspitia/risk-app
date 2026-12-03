"""Output port for AI engine configuration.

Configuration is stored in `configuracion_motor`, with one row per user and
one per organization. The port exposes **one operation per method**: the
repository maps rows and does not decide policies.

Writes use RPC (`SKILL.md` 6.1): creation and updates to the same row must
happen in **one atomic operation**, because the partial unique index per scope
ensures that no one can have duplicate personal configurations.
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from app.domain.entities.model_configuration import ConfiguracionMotor


class ConfiguracionMotorRepository(Protocol):
    """Engine configuration, scoped to a user or organization."""

    async def obtener_por_usuario(self, user_id: UUID) -> ConfiguracionMotor | None: ...

    async def obtener_por_organizacion(
        self, organization_id: UUID
    ) -> ConfiguracionMotor | None: ...

    async def save(self, configuration: ConfiguracionMotor) -> None:
        """Save the configuration for a scope.

        If a row already exists for the scope, **update** it: no one can have
        duplicate personal configurations (HU-04, section 6).
        """
        ...

    async def eliminar_la_personal(self) -> None:
        """Delete the actor's personal configuration.

        Deletion is explicit, not a silent fallback: after deletion, the
        organization configuration applies again (EC-06).
        """
        ...
