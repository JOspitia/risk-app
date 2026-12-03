"""Membership output adapter.

Queries carry the user's **JWT**, not the service key; RLS therefore filters
rows, and the adapter does not decide what can be seen. The adapter maps rows;
the policy lives in the database.

Membership determines isolation (ADR-33): a user's effective role comes from
here, not from `profiles`.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.columns import MEMBERSHIP_COLUMNS
from app.domain.entities.profile import Membership

TABLA_MEMBRESIAS = "organization_members"


class MembresiaRepositorySupabase:
    """Implement the membership port through PostgREST."""

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def record(self, organization_id: UUID, user_id: UUID, role: str) -> None:
        await self._cliente.insertar(
            TABLA_MEMBRESIAS,
            {
                "organization_id": str(organization_id),
                "user_id": str(user_id),
                "role": role,
            },
        )

    async def cambiar_rol(
        self,
        organization_id: UUID,
        user_id: UUID,
        role: str,
    ) -> None:
        """Change the user's role in that organization.

        Both filters are sent as parameters: the request touches only that
        membership row, and RLS determines whether the organization belongs to
        the actor.
        """
        await self._cliente.update(
            TABLA_MEMBRESIAS,
            {
                "organization_id": f"eq.{organization_id}",
                "user_id": f"eq.{user_id}",
            },
            {"role": role},
        )

    async def find(
        self,
        organization_id: UUID,
        user_id: UUID,
    ) -> Membership | None:
        rows = await self._cliente.seleccionar(
            TABLA_MEMBRESIAS,
            MEMBERSHIP_COLUMNS,
            {
                "organization_id": f"eq.{organization_id}",
                "user_id": f"eq.{user_id}",
            },
            limite=1,
        )
        if not rows:
            return None
        return _mapear_membresia(rows[0])

    async def list(self, organization_id: UUID) -> Sequence[Membership]:
        rows = await self._cliente.seleccionar(
            TABLA_MEMBRESIAS,
            MEMBERSHIP_COLUMNS,
            {"organization_id": f"eq.{organization_id}"},
            orden="user_id.asc",
        )
        return [_mapear_membresia(row) for row in rows]


def _mapear_membresia(row: dict[str, Any]) -> Membership:
    """Map a row from `organization_members` to a domain entity."""
    return Membership(
        organization_id=UUID(str(row["organization_id"])),
        user_id=UUID(str(row["user_id"])),
        role=str(row["role"]),
    )
