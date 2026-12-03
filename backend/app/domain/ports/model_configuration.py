"""Output port for AI engine configuration.

Configuration is stored in `model_configurations`, with one row per user and
one per organization. The port exposes **one operation per method**: the
repository maps rows and does not decide policies.

Writes use RPC (`SKILL.md` 6.1): creation and updates to the same row must
happen in **one atomic operation**, because the partial unique index per scope
ensures that no one can have duplicate personal configurations.
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from app.domain.entities.model_configuration import EngineConfiguration


class EngineConfigurationRepository(Protocol):
    """Engine configuration, scoped to a user or organization."""

    async def get_by_user(self, user_id: UUID) -> EngineConfiguration | None: ...

    async def get_by_organization(self, organization_id: UUID) -> EngineConfiguration | None: ...

    async def save(self, configuration: EngineConfiguration) -> None:
        """Save the configuration for a scope.

        If a row already exists for the scope, **update** it: no one can have
        duplicate personal configurations (HU-04, section 6).
        """
        ...

    async def delete_personal(self) -> None:
        """Delete the actor's personal configuration.

        Deletion is explicit, not a silent fallback: after deletion, the
        organization configuration applies again (EC-06).
        """
        ...
