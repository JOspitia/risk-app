"""Typed persistence boundary for personal risk filter preferences."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import UUID

FindingStatus = Literal[
    "open", "in_remediation", "pending_retest", "pending_validation", "accepted", "closed"
]


@dataclass(frozen=True)
class RiskViewFilters:
    report_search: str
    finding_search: str
    finding_status: FindingStatus | None


@dataclass(frozen=True)
class SavedRiskView:
    id: UUID
    name: str
    filters: RiskViewFilters


@dataclass(frozen=True)
class SavedRiskViewScope:
    user_id: UUID
    organization_id: UUID


class SavedRiskViewRepository(Protocol):
    async def list(
        self, scope: SavedRiskViewScope, page: int, size: int
    ) -> tuple[Sequence[SavedRiskView], int]: ...

    async def create(self, scope: SavedRiskViewScope, view: SavedRiskView) -> None: ...

    async def update(self, scope: SavedRiskViewScope, view: SavedRiskView) -> bool: ...
