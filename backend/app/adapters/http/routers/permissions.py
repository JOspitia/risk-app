"""Router for the authenticated user's effective permissions.

Endpoint:

- `GET /api/v1/permissions`: permissions actually granted to the authenticated
  user in their active organization.

No specific permission is required: these are **the user's own**. A deactivated
user has no profile and receives 403, as with other routes (SP-03).

Permissions are resolved **once per request** in the middleware and carried in
`AuditContext`. The role comes from `organizaciones_miembros`; a query parameter
or header cannot change it (CA-06).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.adapters.http.deps import caso_consultar_permisos, contexto_auditoria, requiere_perfil
from app.adapters.http.responses import Respuesta
from app.adapters.http.schemas.roles import PermissionsResource
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.permissions import GetPermissions

router = APIRouter(prefix="/api/v1/permissions", tags=["permissions"])


@router.get("", response_model=Respuesta[PermissionsResource])
async def get_permissions(
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: GetPermissions = Depends(caso_consultar_permisos),
) -> Respuesta[PermissionsResource]:
    """Return the authenticated user's effective permissions.

    No specific permission is required: these are **the user's own**. A
    deactivated user has no profile and receives 403, as with other routes
    (SP-03).
    """
    permissions = await caso.execute(ctx)
    return Respuesta.ok(
        data=PermissionsResource.from_model(permissions),
        message="Permissions retrieved",
    )
