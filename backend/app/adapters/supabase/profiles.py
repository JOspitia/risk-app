"""User profile output adapter.

Queries carry the user's **JWT**, not the service key; RLS therefore filters
rows, and the adapter does not decide what can be seen. The adapter maps rows;
the policy lives in the database.

If the user cannot see their own row, that is not an adapter error: it means
they have no profile, are inactive, or were logically deleted. The response is
the same in all three cases (HU-01 SP-07).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.columns import (
    MEMBERSHIP_COLUMNS,
    PASSWORD_CHANGE_CONFIRMATION_COLUMN,
    PROFILE_ACTIVE_COLUMN,
    PROFILE_COLUMNS,
    PROFILE_ROLE_COLUMN,
)
from app.domain.entities.profile import Membership, Profile

# The user's profile table.
TABLA_PERFILES = "profiles"


class PerfilRepositorySupabase:
    """Implement the profile port through PostgREST."""

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def get(self, user_id: UUID) -> Profile | None:
        rows = await self._cliente.seleccionar(
            TABLA_PERFILES,
            PROFILE_COLUMNS,
            {"id": f"eq.{user_id}"},
            limite=1,
        )
        if not rows:
            return None
        return _mapear_perfil(rows[0])

    async def confirmar_cambio_de_contrasena(self, user_id: UUID) -> None:
        """Clear the `must_change_password` flag on the user's row.

        The filter uses `id` and the request carries the user's JWT: the
        `profiles` update policy allows writes **only** to the user's own row,
        and migration 014's trigger prevents changes to privilege-bearing data.
        """
        await self._cliente.update(
            TABLA_PERFILES,
            {"id": f"eq.{user_id}"},
            {PASSWORD_CHANGE_CONFIRMATION_COLUMN: False},
        )

    async def membresia_actual(self, user_id: UUID) -> Membership | None:
        """Return the current membership: the first by creation order.

        Ordering is explicit because `limit 1` without `order by` is not
        deterministic, and the audit-log context cannot depend on that.
        """
        rows = await self._cliente.seleccionar(
            "organization_members",
            MEMBERSHIP_COLUMNS,
            {"user_id": f"eq.{user_id}"},
            orden="created_at.asc",
            limite=1,
        )
        if not rows:
            return None
        return Membership(
            organization_id=UUID(str(rows[0]["organization_id"])),
            user_id=UUID(str(rows[0]["user_id"])),
            role=str(rows[0]["role"]),
        )

    async def list(self, usuario_ids: Sequence[UUID]) -> Sequence[Profile]:
        """Return profiles for the specified users.

        IDs are sent as request parameters, and the request carries the
        actor's JWT: RLS determines which profiles are visible.
        """
        if not usuario_ids:
            return []
        ids = ",".join(str(user_id) for user_id in usuario_ids)
        rows = await self._cliente.seleccionar(
            TABLA_PERFILES,
            PROFILE_COLUMNS,
            {"id": f"in.({ids})"},
            orden="first_name.asc",
        )
        return [_mapear_perfil(row) for row in rows]

    async def record(self, profile: Profile) -> None:
        """Create the profile for a newly created user.

        The write carries the actor's JWT: the `perfiles_alta` policy requires
        `usuarios.gestionar`, and the use case has already checked that permission.
        """
        await self._cliente.insertar(
            TABLA_PERFILES,
            {
                "id": str(profile.id),
                "first_name": profile.first_names,
                "last_name": profile.last_name,
                "second_last_name": profile.second_last_name,
                "display_name": profile.display_name,
                "email": profile.email,
                "role": profile.role,
                "organization_id": (
                    str(profile.organization_id) if profile.organization_id else None
                ),
                "must_change_password": profile.must_change_password,
                "active": profile.active,
            },
        )

    async def cambiar_rol(self, user_id: UUID, role: str) -> None:
        """Change the role recorded in the profile.

        The **effective** role is stored in membership (ADR-33); this is the
        copy maintained in the profile.
        """
        await self._cliente.update(
            TABLA_PERFILES,
            {"id": f"eq.{user_id}"},
            {PROFILE_ROLE_COLUMN: role},
        )

    async def cambiar_estado(self, user_id: UUID, active: bool) -> None:
        """Activate or deactivate the user's account.

        `active = false` makes the permission resolver return an empty set:
        the account immediately loses access without depending on `auth.users`.
        """
        await self._cliente.update(
            TABLA_PERFILES,
            {"id": f"eq.{user_id}"},
            {PROFILE_ACTIVE_COLUMN: active},
        )

    async def marcar_debe_cambiar_contrasena(self, user_id: UUID) -> None:
        """Set the credential-change flag again (EC-06)."""
        await self._cliente.update(
            TABLA_PERFILES,
            {"id": f"eq.{user_id}"},
            {PASSWORD_CHANGE_CONFIRMATION_COLUMN: True},
        )


def _mapear_perfil(row: dict[str, Any]) -> Profile:
    """Map a `profiles` row to a domain entity, column by column."""
    return Profile(
        id=UUID(str(row["id"])),
        first_names=str(row["first_name"]),
        last_name=str(row["last_name"]),
        second_last_name=_texto_opcional(row.get("second_last_name")),
        display_name=_texto_opcional(row.get("display_name")),
        email=str(row["email"]),
        role=str(row["role"]),
        organization_id=UUID(str(row["organization_id"])) if row.get("organization_id") else None,
        must_change_password=bool(row["must_change_password"]),
        active=bool(row["active"]),
    )


def _texto_opcional(value: Any) -> str | None:
    if value is None:
        return None
    texto = str(value)
    return texto or None


def _uuid_opcional(value: Any) -> UUID | None:
    if value is None:
        return None
    return UUID(str(value))
