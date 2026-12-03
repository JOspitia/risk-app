"""Use case for retrieving a member's profile.

This handles `GET /api/v1/usuarios/{usuario_id}`. Its specific rule is the
**order of checks** (ADR-30):

1. Check the permission **first**: without `usuarios.gestionar`, return 403 and
   **do not query** the row (CA-04).
2. Query the row **afterward**: if it is not found (it does not exist, or RLS
   filtered it because it belongs to another organization), return 404 (CA-04b, CA-11).

The surrounding rule is: **permission governs the action, not ownership**
(CA-10). A user without permission can still view their own profile: visibility
does not depend on permission, but the action does.

HU-02 uses this resource to validate the mechanism with `perfiles`, the
resource that already has organization-level RLS. Each module's specific
resource (documents, templates) is introduced with its HU.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO, profile_to_dto
from app.domain.errors import NotFoundError
from app.domain.ports.profiles import PerfilRepository

# The permission required to view another person's profile.
PERMISO_VER_MIEMBROS = "users.manage"


@dataclass(frozen=True)
class ObtenerMiembro:
    """Return the profile of a member in the actor's organization."""

    profiles: PerfilRepository

    async def execute(self, user_id: UUID, ctx: AuditContext) -> ProfileDTO:
        """Return the member's profile.

        Return 403 when the actor lacks permission, and 404 when the member
        does not exist or belongs to another organization.
        """
        ctx.require(PERMISO_VER_MIEMBROS)

        profile = await self.profiles.get(user_id)
        if profile is None:
            raise NotFoundError("The user does not exist in this organization")

        membership = await self.profiles.membresia_actual(user_id)
        return profile_to_dto(profile, membership)
