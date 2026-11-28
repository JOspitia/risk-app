"""Router de los miembros de la organizacion.

Lo que hay:

- `GET /api/v1/usuarios`: los usuarios de la organizacion, con su rol y su
  estado.
- `POST /api/v1/usuarios`: el alta de un usuario, con credencial temporal
  enviada por correo.
- `GET /api/v1/usuarios/{usuario_id}`: el perfil de un miembro.
- `PATCH /api/v1/usuarios/{usuario_id}`: el rol, la organizacion o el estado
  de un miembro.
- `POST /api/v1/usuarios/{usuario_id}/credencial`: el reenvio de la credencial
  temporal.

El caso de uso comprueba el permiso **antes** de consultar la fila, y la
fila que no aparece (otra organizacion) es 404 en la lectura y 403 en la
escritura: el mecanismo de ADR-30, validado contra `perfiles`, que es el
recurso con RLS por organizacion que ya existe (HU-02, CA-04, CA-04b, CA-10 y
CA-11), y las cuatro capacidades de aprovisionamiento de la HU-03.

**El router no decide permisos.** Cada caso de uso comprueba el suyo, en el
caso de uso (CA-03).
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
from app.adapters.http.schemas.auth import PerfilResource
from app.adapters.http.schemas.usuarios import (
    CrearUsuarioRequest,
    ModificarUsuarioRequest,
    UsuarioResource,
)
from app.application.audit.contexto import AuditContext
from app.application.dto.usuario import (
    CrearUsuarioCommand,
    ModificarUsuarioCommand,
    ReenviarCredencialCommand,
)
from app.application.use_cases.crear_usuario import CrearUsuario
from app.application.use_cases.listar_usuarios import ListarUsuarios
from app.application.use_cases.modificar_usuario import ModificarUsuario
from app.application.use_cases.obtener_miembro import ObtenerMiembro
from app.application.use_cases.reenviar_credencial import ReenviarCredencial

router = APIRouter(prefix="/api/v1/usuarios", tags=["usuarios"])


@router.get("", response_model=Respuesta[list[UsuarioResource]])
async def listar_usuarios(
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarUsuarios = Depends(caso_listar_usuarios),
) -> Respuesta[list[UsuarioResource]]:
    """Los usuarios de la organizacion, con su rol y su estado.

    Exige `usuarios.gestionar`: sin el, la respuesta es 403.
    """
    usuarios = await caso.ejecutar(ctx)
    return Respuesta.ok(
        data=[UsuarioResource.from_model(usuario) for usuario in usuarios],
        mensaje="Usuarios consultados",
    )


@router.post("", response_model=Respuesta[UsuarioResource], status_code=status.HTTP_201_CREATED)
async def crear_usuario(
    cmd: CrearUsuarioRequest,
    ctx: AuditContext = Depends(contexto_de_creacion_usuario),
    caso: CrearUsuario = Depends(caso_crear_usuario),
) -> Respuesta[UsuarioResource]:
    """Crea un usuario y le envia la credencial temporal por correo.

    Exige `usuarios.gestionar`. La contrasena la genera el sistema y **no
    viaja de vuelta**: la respuesta es el recurso del usuario, sin credencial
    (CA-02). Si el correo ya esta en uso, la respuesta es 409; si el rol no
    existe, 422 y el usuario no se crea.
    """
    usuario = await caso.ejecutar(
        cmd=CrearUsuarioCommand(
            nombres=cmd.nombres,
            apellido_1=cmd.apellido_1,
            apellido_2=cmd.apellido_2,
            correo=cmd.correo,
            rol=cmd.rol,
            organizacion_id=cmd.organizacion_id,
        ),
        ctx=ctx,
    )
    return Respuesta.ok(
        data=UsuarioResource.from_model(usuario),
        mensaje="Usuario creado. Se le envio la credencial por correo.",
    )


@router.get("/{usuario_id}", response_model=Respuesta[PerfilResource])
async def obtener_miembro(
    usuario_id: UUID,
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerMiembro = Depends(caso_obtener_miembro),
) -> Respuesta[PerfilResource]:
    """El perfil de un miembro de la organizacion.

    Exige `usuarios.gestionar`: sin el, la respuesta es 403 y la fila ni se
    consulta. Con el permiso pero sin fila visible (otra organizacion), la
    respuesta es 404.
    """
    perfil = await caso.ejecutar(usuario_id, ctx)
    return Respuesta.ok(data=PerfilResource.from_model(perfil), mensaje="Perfil consultado")


@router.patch("/{usuario_id}", response_model=Respuesta[UsuarioResource])
async def modificar_usuario(
    usuario_id: UUID,
    cmd: ModificarUsuarioRequest,
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ModificarUsuario = Depends(caso_modificar_usuario),
) -> Respuesta[UsuarioResource]:
    """Cambia el rol, la organizacion o el estado de un miembro.

    Exige `usuarios.gestionar`. Lo que no viene, se queda. Un rol que no
    existe es 422, un usuario de otra organizacion es 403 y desactivar al
    ultimo administrador activo es 422.
    """
    usuario = await caso.ejecutar(
        cmd=ModificarUsuarioCommand(
            usuario_id=usuario_id,
            rol=cmd.rol,
            organizacion_id=cmd.organizacion_id,
            activo=cmd.activo,
        ),
        ctx=ctx,
    )
    return Respuesta.ok(data=UsuarioResource.from_model(usuario), mensaje="Usuario modificado")


@router.post("/{usuario_id}/credencial", response_model=Respuesta[UsuarioResource])
async def reenviar_credencial(
    usuario_id: UUID,
    ctx: AuditContext = Depends(contexto_de_reenvio_de_credencial),
    caso: ReenviarCredencial = Depends(caso_reenviar_credencial),
) -> Respuesta[UsuarioResource]:
    """Reenvia la credencial temporal de un usuario existente.

    Es el remedio de SP-08 (el correo no pudo enviarse) y de SP-14 (el correo
    ya existia y no se creo un duplicado). La credencial anterior deja de
    servir: se genera una nueva y se vuelve a pedir el cambio en el primer
    inicio de sesion.
    """
    usuario = await caso.ejecutar(
        cmd=ReenviarCredencialCommand(usuario_id=usuario_id),
        ctx=ctx,
    )
    return Respuesta.ok(
        data=UsuarioResource.from_model(usuario),
        mensaje="Credencial reenviada",
    )
