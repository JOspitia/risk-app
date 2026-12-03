"""Output port for user profiles.

Defined by the domain and implemented by the infrastructure (`adapters/supabase`).
The domain does not know Supabase exists, so the method refers to profiles
and memberships, not tables or tokens.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from app.domain.entities.profile import Membership, Profile


class PerfilRepository(Protocol):
    """Read the user's profile and active organization."""

    async def get(self, user_id: UUID) -> Profile | None:
        """Return the user's profile, or `None` if they have no row.

        `None` covers both cases the backend cannot distinguish with the
        user's JWT: the row does not exist, or RLS hides it (because the user
        is inactive or soft-deleted).
        """
        ...

    async def membresia_actual(self, user_id: UUID) -> Membership | None:
        """Return the user's current membership, or `None` if they have none.

        The effective organization and role come from here, not from
        `perfiles` (ADR-33).
        """
        ...

    async def confirmar_cambio_de_contrasena(self, user_id: UUID) -> None:
        """Confirm the user's credential change.

        Clear the `debe_cambiar_contrasena` flag on the user's row.
        **This does not change the credential**: it lives in Supabase Auth
        (ADR-05) and is outside this project.

        The method does not specify which row it writes to: it is the row for
        the `usuario_id` it receives, and the database does not allow another.
        """
        ...

    async def list(self, usuario_ids: Sequence[UUID]) -> Sequence[Profile]:
        """The profiles for those users.

        The request carries the actor's JWT, so RLS determines which profiles
        appear: profiles from another organization do not.
        """
        ...

    async def record(self, profile: Profile) -> None:
        """Create the profile for a newly created user.

        The row is written with the **actor's** credential, not the service
        key: the `perfiles_alta` policy requires `usuarios.gestionar`, and the
        permission has already been checked in the use case.
        """
        ...

    async def cambiar_rol(self, user_id: UUID, role: str) -> None:
        """Change the role recorded on the profile.

        The **effective** role lives in the membership (ADR-33); this is the
        copy maintained by the profile.
        """
        ...

    async def cambiar_estado(self, user_id: UUID, active: bool) -> None:
        """Activate or deactivate the user's account.

        `activo = false` causes the permission resolver to return an empty
        set without querying `auth.users` on every request.
        """
        ...

    async def marcar_debe_cambiar_contrasena(self, user_id: UUID) -> None:
        """Raise the credential-change flag again.

        This is what resending does: the new credential is for one-time use,
        and the user must change it at their first sign-in (EC-06).
        """
        ...
