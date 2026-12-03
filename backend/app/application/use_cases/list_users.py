"""Use case for listing organization users.

The role comes from the membership, not from `perfiles` (ADR-33). The profile
stores a copy of the role, while the membership is the source of truth for
organization isolation: if the copies differ, the membership role applies.

The list requires **two** queries: memberships identify which users belong to
the organization, and profiles provide their names. The request carries the
actor's JWT, so RLS determines which members are visible; users from other
organizations do not appear.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.audit.context import AuditContext
from app.application.dto.user import UsuarioDTO, usuario_a_dto
from app.application.use_cases.user_administration import (
    PERMISO_GESTIONAR_USUARIOS,
    organizacion_del_actor,
)
from app.domain.ports.memberships import MembresiaRepository
from app.domain.ports.profiles import PerfilRepository


@dataclass(frozen=True)
class ListarUsuarios:
    """Members of the actor's organization, with their roles and status."""

    profiles: PerfilRepository
    memberships: MembresiaRepository

    async def execute(self, ctx: AuditContext) -> list[UsuarioDTO]:
        """Return the users in the actor's organization.

        Requires `usuarios.gestionar`; otherwise, raise a 403 domain error.
        """
        ctx.require(PERMISO_GESTIONAR_USUARIOS)
        organization_id = organizacion_del_actor(ctx)

        memberships = await self.memberships.list(organization_id)
        if not memberships:
            return []

        profiles = await self.profiles.list([membership.user_id for membership in memberships])
        roles = {membership.user_id: membership for membership in memberships}

        return [
            usuario_a_dto(profile, roles.get(profile.id))
            for profile in profiles
            if profile.id in roles
        ]
