"""Router for the role catalog.

What it provides:

- `GET /api/v1/roles`: the role catalog and the authenticated user's effective permissions.
- `POST /api/v1/roles`: create a catalog role.
- `PATCH /api/v1/roles/{role_key}`: update a role's name or permission matrix.
- `DELETE /api/v1/roles/{role_key}`: delete a catalog role.

The authenticated user's effective permissions are also available at
`/api/v1/permissions`.

**The router does not authorize requests.** Each use case checks its own
permission (CA-03); the router only orchestrates and selects the status code.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.adapters.http.deps import (
    audit_context,
    case_create_role,
    case_delete_role,
    case_query_catalog,
    case_update_role,
    role_creation_context,
    role_deletion_context,
    role_update_context,
)
from app.adapters.http.responses import ApiResponse
from app.adapters.http.schemas.roles import (
    CreateRoleRequest,
    RoleCatalogResource,
    RoleResource,
    UpdateRoleRequest,
)
from app.application.audit.context import AuditContext
from app.application.dto.catalog import CreateRoleCommand, UpdateRoleCommand
from app.application.use_cases.manage_roles import CreateRole, DeleteRole, UpdateRole
from app.application.use_cases.query_catalog import QueryCatalog

router = APIRouter(prefix="/api/v1/roles", tags=["roles"])


@router.get("", response_model=ApiResponse[RoleCatalogResource])
async def get_role_catalog(
    ctx: AuditContext = Depends(audit_context),
    case: QueryCatalog = Depends(case_query_catalog),
) -> ApiResponse[RoleCatalogResource]:
    """Return the role catalog with the authenticated user's effective permissions.

    Requires `organization.manage` or `users.manage`; without either,
    the response is 403.
    """
    catalog = await case.execute(ctx)
    return ApiResponse.ok(
        data=RoleCatalogResource.from_model(catalog),
        message="Catalog retrieved",
    )


@router.post("", response_model=ApiResponse[RoleResource], status_code=status.HTTP_201_CREATED)
async def create_role(
    cmd: CreateRoleRequest,
    ctx: AuditContext = Depends(role_creation_context),
    case: CreateRole = Depends(case_create_role),
) -> ApiResponse[RoleResource]:
    """Create a role in the catalog.

    Requires `users.manage`. If the key already exists, the response is
    409 (SP-07). Built-in roles are not created here.
    """
    role = await case.execute(
        CreateRoleCommand(
            key=cmd.key,
            name=cmd.name,
            description=cmd.description,
            permissions=tuple(cmd.permissions),
        ),
        ctx,
    )
    return ApiResponse.ok(data=RoleResource.from_model(role), message="Role created")


@router.patch("/{role_key}", response_model=ApiResponse[RoleResource])
async def update_role(
    role_key: str,
    cmd: UpdateRoleRequest,
    ctx: AuditContext = Depends(role_update_context),
    case: UpdateRole = Depends(case_update_role),
) -> ApiResponse[RoleResource]:
    """Update a role's name, description, or permission matrix.

    Requires `users.manage`. A built-in role returns 422 (SP-05); a
    missing role returns 404.
    """
    role = await case.execute(
        UpdateRoleCommand(
            key=role_key,
            name=cmd.name,
            description=cmd.description,
            permissions=tuple(cmd.permissions) if cmd.permissions is not None else None,
        ),
        ctx,
    )
    return ApiResponse.ok(data=RoleResource.from_model(role), message="Role updated")


@router.delete("/{role_key}", response_model=ApiResponse[RoleResource])
async def delete_role(
    role_key: str,
    ctx: AuditContext = Depends(role_deletion_context),
    case: DeleteRole = Depends(case_delete_role),
) -> ApiResponse[RoleResource]:
    """Delete a role and its permission matrix.

    Requires `users.manage`. A built-in role returns 422 (SP-06); a
    missing role returns 404.
    """
    role = await case.execute(role_key, ctx)
    return ApiResponse.ok(data=RoleResource.from_model(role), message="Role deleted")
