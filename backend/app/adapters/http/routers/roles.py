"""Router for the role catalog.

Lo que hay:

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
    caso_actualizar_rol,
    caso_consultar_catalogo,
    caso_crear_rol,
    caso_eliminar_rol,
    contexto_auditoria,
    contexto_de_creacion_rol,
    contexto_de_eliminacion_rol,
    contexto_de_modificacion_rol,
)
from app.adapters.http.responses import Respuesta
from app.adapters.http.schemas.roles import (
    CreateRoleRequest,
    RoleCatalogResource,
    RoleResource,
    UpdateRoleRequest,
)
from app.application.audit.context import AuditContext
from app.application.dto.catalog import ActualizarRolCommand, CrearRolCommand
from app.application.use_cases.manage_roles import ActualizarRol, CrearRol, EliminarRol
from app.application.use_cases.query_catalog import ConsultarCatalogo

router = APIRouter(prefix="/api/v1/roles", tags=["roles"])


@router.get("", response_model=Respuesta[RoleCatalogResource])
async def get_role_catalog(
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ConsultarCatalogo = Depends(caso_consultar_catalogo),
) -> Respuesta[RoleCatalogResource]:
    """Return the role catalog with the authenticated user's effective permissions.

    Requires `organizacion.gestionar` or `usuarios.gestionar`; without either,
    the response is 403.
    """
    catalogo = await caso.execute(ctx)
    return Respuesta.ok(
        data=RoleCatalogResource.from_model(catalogo),
        message="Catalog retrieved",
    )


@router.post("", response_model=Respuesta[RoleResource], status_code=status.HTTP_201_CREATED)
async def create_role(
    cmd: CreateRoleRequest,
    ctx: AuditContext = Depends(contexto_de_creacion_rol),
    caso: CrearRol = Depends(caso_crear_rol),
) -> Respuesta[RoleResource]:
    """Create a role in the catalog.

    Requires `usuarios.gestionar`. If the key already exists, the response is
    409 (SP-07). Built-in roles are not created here.
    """
    role = await caso.execute(
        CrearRolCommand(
            key=cmd.key,
            name=cmd.name,
            description=cmd.description,
            permissions=tuple(cmd.permissions),
        ),
        ctx,
    )
    return Respuesta.ok(data=RoleResource.from_model(role), message="Role created")


@router.patch("/{role_key}", response_model=Respuesta[RoleResource])
async def update_role(
    role_key: str,
    cmd: UpdateRoleRequest,
    ctx: AuditContext = Depends(contexto_de_modificacion_rol),
    caso: ActualizarRol = Depends(caso_actualizar_rol),
) -> Respuesta[RoleResource]:
    """Update a role's name, description, or permission matrix.

    Requires `usuarios.gestionar`. A built-in role returns 422 (SP-05); a
    missing role returns 404.
    """
    role = await caso.execute(
        ActualizarRolCommand(
            key=role_key,
            name=cmd.name,
            description=cmd.description,
            permissions=tuple(cmd.permissions) if cmd.permissions is not None else None,
        ),
        ctx,
    )
    return Respuesta.ok(data=RoleResource.from_model(role), message="Role updated")


@router.delete("/{role_key}", response_model=Respuesta[RoleResource])
async def delete_role(
    role_key: str,
    ctx: AuditContext = Depends(contexto_de_eliminacion_rol),
    caso: EliminarRol = Depends(caso_eliminar_rol),
) -> Respuesta[RoleResource]:
    """Delete a role and its permission matrix.

    Requires `usuarios.gestionar`. A built-in role returns 422 (SP-06); a
    missing role returns 404.
    """
    role = await caso.execute(role_key, ctx)
    return Respuesta.ok(data=RoleResource.from_model(role), message="Role deleted")
