"""Router for the authenticated user's effective permissions.

Endpoint:

- `GET /api/v1/permissions`: permissions actually granted to the authenticated
  user in their active organization.

No specific permission is required: these are **the user's own**. A deactivated
user has no profile and receives 403, as with other routes (SP-03).

Permissions are resolved **once per request** in the middleware and carried in
`AuditContext`. The role comes from `organization_members`; a query parameter
or header cannot change it (CA-06).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.adapters.http.deps import audit_context, case_query_permissions, require_profile
from app.adapters.http.responses import ApiResponse
from app.adapters.http.schemas.roles import PermissionsResource
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.permissions import GetPermissions

router = APIRouter(prefix="/api/v1/permissions", tags=["permissions"])


@router.get("", response_model=ApiResponse[PermissionsResource])
async def get_permissions(
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: GetPermissions = Depends(case_query_permissions),
) -> ApiResponse[PermissionsResource]:
    """Return the authenticated user's effective permissions.

    No specific permission is required: these are **the user's own**. A
    deactivated user has no profile and receives 403, as with other routes
    (SP-03).
    """
    permissions = await case.execute(ctx)
    return ApiResponse.ok(
        data=PermissionsResource.from_model(permissions),
        message="Permissions retrieved",
    )
