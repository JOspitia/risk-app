"""Caso de uso: modificar un usuario de la organizacion.

Es el caso de uso de `PATCH /api/v1/usuarios/{usuario_id}`. Lo que no viene en
la peticion se queda: la peticion puede cambiar el rol, la organizacion o el
estado, y cada cambio es opcional.

Las reglas propias son cuatro, y todas son de negocio:

1. **El permiso se comprueba primero** (ADR-30): sin `usuarios.gestionar` la
   respuesta es 403 y la fila ni se consulta (CA-06, SP-01).
2. **El usuario tiene que ser de la organizacion del actor**. Si no aparece
   pero la cuenta existe, es de otra organizacion: 403 (SP-11, CA-09). Si la
   cuenta tampoco existe, 404.
3. **Un usuario desactivado no se edita**: se reactiva y despues se cambia su
   rol (SP-12).
4. **Un administrador no se quita permisos a si mismo** (SP-10) y **la
   organizacion no puede quedar sin un administrador activo** (SP-09).

**El rol efectivo sale de la membresia** (ADR-33), y por eso el cambio se
escribe ahi primero: los permisos se resuelven por consulta, sin cache, asi
que el cambio aplica en la peticion siguiente (CA-12).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import NoReturn
from uuid import UUID

from app.application.audit.contexto import AuditContext
from app.application.dto.usuario import ModificarUsuarioCommand, UsuarioDTO, usuario_a_dto
from app.application.use_cases.administracion_usuarios import (
    PERMISO_GESTIONAR_USUARIOS,
    contar_administradores_activos,
    organizacion_del_actor,
    roles_de_administrador,
)
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.entities.perfil import Membresia
from app.domain.errors import (
    CambioDeRolPropioError,
    NoEncontradoError,
    ProhibidoError,
    RolDesconocidoError,
    UltimoAdministradorError,
    UsuarioDesactivadoError,
)
from app.domain.ports.administracion_usuarios import AdministradorUsuarios
from app.domain.ports.auditoria import AuditoriaRepository
from app.domain.ports.catalogo_roles import CatalogoRolesRepository
from app.domain.ports.membresias import MembresiaRepository
from app.domain.ports.perfiles import PerfilRepository

ACCION_ROL_MODIFICADO = "usuario.rol_modificado"
ACCION_USUARIO_DESACTIVADO = "usuario.desactivado"
ACCION_USUARIO_REACTIVADO = "usuario.reactivado"


@dataclass(frozen=True)
class ModificarUsuario:
    """Cambia el rol, la organizacion o el estado de un miembro."""

    perfiles: PerfilRepository
    membresias: MembresiaRepository
    catalogo: CatalogoRolesRepository
    administrador: AdministradorUsuarios
    auditoria: AuditoriaRepository

    async def ejecutar(
        self,
        cmd: ModificarUsuarioCommand,
        ctx: AuditContext,
    ) -> UsuarioDTO:
        """El usuario, ya modificado.

        403 sin el permiso o sobre un usuario de otra organizacion, 404 si el
        usuario no existe, 422 si el rol no existe, si el usuario esta
        desactivado o si la operacion dejaria a la organizacion sin
        administrador.
        """
        ctx.exige(PERMISO_GESTIONAR_USUARIOS)
        organizacion_id = organizacion_del_actor(ctx)

        # 1. El usuario tiene que ser de la organizacion del actor.
        membresia = await self.membresias.buscar(organizacion_id, cmd.usuario_id)
        if membresia is None:
            await self._responder_por_usuario_invisible(cmd.usuario_id)
        perfil = await self.perfiles.obtener(cmd.usuario_id)
        if perfil is None:
            raise NoEncontradoError("The user does not exist in this organization")

        # 2. La organizacion la determina el actor, no el cuerpo.
        if cmd.organizacion_id is not None and cmd.organizacion_id != organizacion_id:
            raise ProhibidoError(
                "Solo se pueden modificar usuarios de la organizacion del administrador",
            )

        # 3. El rol tiene que existir en la matriz (SP-06).
        rol_nuevo = None
        if cmd.rol is not None:
            rol_nuevo = await self.catalogo.obtener(cmd.rol)
            if rol_nuevo is None:
                raise RolDesconocidoError(clave=cmd.rol)

        # 4. Un usuario desactivado no se edita sin reactivarlo (SP-12).
        if not perfil.activo and cmd.rol is not None and cmd.activo is not True:
            raise UsuarioDesactivadoError()

        # 5. Un administrador no se quita permisos a si mismo (SP-10).
        if rol_nuevo is not None and cmd.usuario_id == ctx.usuario_id:
            await self._verificar_rol_propio(membresia.rol, rol_nuevo.permisos)

        # 6. The organization cannot be left without an active administrator.
        if cmd.activo is False and perfil.activo:
            await self._verificar_administradores_restantes(organizacion_id, membresia)

        # 7. Las escrituras. El rol efectivo va primero en la membresia, que
        #    es la que consulta el resolutor de permisos (ADR-33).
        if cmd.rol is not None:
            await self.membresias.cambiar_rol(organizacion_id, cmd.usuario_id, cmd.rol)
            await self.perfiles.cambiar_rol(cmd.usuario_id, cmd.rol)
            await self._registrar(ACCION_ROL_MODIFICADO, cmd, ctx, {"rol": cmd.rol})

        if cmd.activo is not None:
            await self.perfiles.cambiar_estado(cmd.usuario_id, cmd.activo)
            if cmd.activo:
                await self.administrador.reactivar(cmd.usuario_id)
                await self._registrar(
                    ACCION_USUARIO_REACTIVADO,
                    cmd,
                    ctx,
                    {"activo": True},
                )
            else:
                await self.administrador.desactivar(cmd.usuario_id)
                await self._registrar(
                    ACCION_USUARIO_DESACTIVADO,
                    cmd,
                    ctx,
                    {"activo": False},
                )

        rol_efectivo = cmd.rol if cmd.rol is not None else membresia.rol
        activo_efectivo = cmd.activo if cmd.activo is not None else perfil.activo
        return usuario_a_dto(
            replace(perfil, rol=rol_efectivo, activo=activo_efectivo),
            replace(membresia, rol=rol_efectivo),
        )

    async def _responder_por_usuario_invisible(self, usuario_id: UUID) -> NoReturn:
        """Distingue "no existe" de "es de otra organizacion" (SP-11).

        RLS esconde la fila del usuario de otra organizacion, y con el solo
        JWT del actor no hay manera de saber si existe. La cuenta del
        proveedor de identidad si lo dice: existe pero no es de esta
        organizacion.
        """
        if await self.administrador.existe(usuario_id):
            raise ProhibidoError("The user belongs to another organization")
        raise NoEncontradoError("The user does not exist in this organization")

    async def _verificar_rol_propio(
        self,
        rol_actual: str,
        permisos_nuevos: tuple[str, ...],
    ) -> None:
        """Un administrador no se cambia a si mismo un rol con menos permisos.

        El rol nuevo tiene que incluir **todos** los permisos del rol actual:
        si no, es un rol con menos permisos (SP-10).
        """
        actual = await self.catalogo.obtener(rol_actual)
        if actual is None:
            return
        if not set(permisos_nuevos).issuperset(actual.permisos):
            raise CambioDeRolPropioError()

    async def _verificar_administradores_restantes(
        self,
        organizacion_id: UUID,
        membresia: Membresia,
    ) -> None:
        """The organization cannot be left without an active administrator.

        Un administrador desactivado no administra nada, asi que no cuenta
        (SP-09).
        """
        roles_admin = await roles_de_administrador(self.catalogo)
        if membresia.rol not in roles_admin:
            return
        activos = await contar_administradores_activos(
            self.perfiles,
            self.membresias,
            self.catalogo,
            organizacion_id,
        )
        if activos <= 1:
            raise UltimoAdministradorError()

    async def _registrar(
        self,
        accion: str,
        cmd: ModificarUsuarioCommand,
        ctx: AuditContext,
        detalles: dict[str, object],
    ) -> None:
        """Deja el cambio en la bitacora, con el actor y el usuario afectado."""
        await self.auditoria.registrar(
            EventoAuditoria(
                actor=ctx.nombre or str(ctx.usuario_id),
                accion=ctx.accion or accion,
                entidad="usuario",
                usuario_id=ctx.usuario_id,
                entidad_id=cmd.usuario_id,
                organizacion_id=ctx.organizacion_id,
                detalles=detalles,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
