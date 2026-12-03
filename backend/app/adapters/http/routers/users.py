"""Router for organization members.

Endpoints:

- `GET /api/v1/users`: list organization users with their roles and status.
- `POST /api/v1/users`: create a user and email temporary credentials.
- `GET /api/v1/users/{user_id}`: retrieve a member profile.
- `PATCH /api/v1/users/{user_id}`: update a member's role, organization, or status.
- `POST /api/v1/users/{user_id}/credentials`: resend temporary credentials.

The use case checks permission **before** querying a row. A row hidden by
another organization's RLS returns 404 on reads and 403 on writes. This is
the ADR-30 mechanism, verified against `perfiles` (HU-02, CA-04, CA-04b, CA-10,
and CA-11), and it supports HU-03 user provisioning.

**The router does not authorize requests.** Each use case checks its own
permission (CA-03).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.adapters.http.deps import (
    caso_crear_usuario,
    caso_listar_usuarios,
    caso_modificar_usuario,
    caso_obtener_miembro,
    caso_reenviar_credencial,
    contexto_auditoria,
    contexto_de_creacion_usuario,
    contexto_de_reenvio_de_credencial,
)
from app.adapters.http.responses import Respuesta
from app.adapters.http.schemas.auth import ProfileResource
from app.adapters.http.schemas.users import (
    CreateUserRequest,
    UpdateUserRequest,
    UserResource,
)
from app.application.audit.context import AuditContext
from app.application.dto.user import (
    CrearUsuarioCommand,
    ModificarUsuarioCommand,
    ReenviarCredencialCommand,
)
from app.application.use_cases.create_user import CrearUsuario
from app.application.use_cases.get_member import ObtenerMiembro
from app.application.use_cases.list_users import ListarUsuarios
from app.application.use_cases.resend_credential import ReenviarCredencial
from app.application.use_cases.update_user import ModificarUsuario

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.get("", response_model=Respuesta[list[UserResource]])
async def list_users(
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarUsuarios = Depends(caso_listar_usuarios),
) -> Respuesta[list[UserResource]]:
    """List organization users with their roles and status.

    Requires `usuarios.gestionar`; without it, the response is 403.
    """
    usuarios = await caso.execute(ctx)
    return Respuesta.ok(
        data=[UserResource.from_model(user) for user in usuarios],
        message="Users retrieved",
    )


@router.post("", response_model=Respuesta[UserResource], status_code=status.HTTP_201_CREATED)
async def create_user(
    cmd: CreateUserRequest,
    ctx: AuditContext = Depends(contexto_de_creacion_usuario),
    caso: CrearUsuario = Depends(caso_crear_usuario),
) -> Respuesta[UserResource]:
    """Create a user and email temporary credentials.

    Requires `usuarios.gestionar`. The system generates the password and
    **never returns it** (CA-02). An existing email returns 409; an unknown
    role returns 422 without creating the user.
    """
    user = await caso.execute(
        cmd=CrearUsuarioCommand(
            first_names=cmd.first_name,
            last_name=cmd.last_name,
            second_last_name=cmd.second_last_name,
            email=cmd.email,
            role=cmd.role,
            organization_id=cmd.organization_id,
        ),
        ctx=ctx,
    )
    return Respuesta.ok(
        data=UserResource.from_model(user),
        message="User created. Credentials were sent by email.",
    )


@router.get("/{user_id}", response_model=Respuesta[ProfileResource])
async def get_member_profile(
    user_id: UUID,
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerMiembro = Depends(caso_obtener_miembro),
) -> Respuesta[ProfileResource]:
    """Return an organization member's profile.

    Requires `usuarios.gestionar`; without it, the response is 403 and no row
    is queried. With permission but no visible row (another organization),
    the response is 404.
    """
    profile = await caso.execute(user_id, ctx)
    return Respuesta.ok(data=ProfileResource.from_model(profile), message="Profile retrieved")


@router.patch("/{user_id}", response_model=Respuesta[UserResource])
async def update_user(
    user_id: UUID,
    cmd: UpdateUserRequest,
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ModificarUsuario = Depends(caso_modificar_usuario),
) -> Respuesta[UserResource]:
    """Update a member's role, organization, or active status.

    Requires `usuarios.gestionar`. Omitted fields remain unchanged. An unknown
    role returns 422, another organization's user returns 403, and deactivating
    the last active administrator returns 422.
    """
    user = await caso.execute(
        cmd=ModificarUsuarioCommand(
            user_id=user_id,
            role=cmd.role,
            organization_id=cmd.organization_id,
            active=cmd.active,
        ),
        ctx=ctx,
    )
    return Respuesta.ok(data=UserResource.from_model(user), message="User updated")


@router.post("/{user_id}/credentials", response_model=Respuesta[UserResource])
async def resend_credentials(
    user_id: UUID,
    ctx: AuditContext = Depends(contexto_de_reenvio_de_credencial),
    caso: ReenviarCredencial = Depends(caso_reenviar_credencial),
) -> Respuesta[UserResource]:
    """Resend temporary credentials for an existing user.

    This handles SP-08 (email delivery failed) and SP-14 (the address already
    existed, so no duplicate was created). The previous credential stops
    working; a new one is generated and must be changed at sign-in.
    """
    user = await caso.execute(
        cmd=ReenviarCredencialCommand(user_id=user_id),
        ctx=ctx,
    )
    return Respuesta.ok(
        data=UserResource.from_model(user),
        message="Credentials resent",
    )
