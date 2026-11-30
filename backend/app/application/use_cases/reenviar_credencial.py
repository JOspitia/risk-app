"""Caso de uso: reenviar la credencial temporal de un usuario existente.

Es el caso de uso de `POST /api/v1/usuarios/{usuario_id}/credencial`. Es el
remedio de dos caminos de la HU-03:

- **SP-08**: el proveedor de correo fallo y la cuenta quedo creada sin que el
  usuario recibiera su credencial.
- **SP-14**: el correo ya existia en `auth.users` y el administrador reenvia
  la credencial al usuario existente en vez de crear un duplicado.

La regla propia es que **la credencial anterior deja de servir**: se genera
una nueva, se establece en la cuenta y se vuelve a levantar la bandera de
cambio de contrasena (EC-06). Es lo unico que hace segura la credencial de un
solo uso: la que se envia por correo no se guarda en ningun lado, asi que
reenviar es la unica forma de recuperarla.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from app.application.audit.contexto import AuditContext
from app.application.dto.usuario import ReenviarCredencialCommand, UsuarioDTO, usuario_a_dto
from app.application.use_cases.administracion_usuarios import (
    PERMISO_GESTIONAR_USUARIOS,
    organizacion_del_actor,
)
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.errors import NoEncontradoError, NotificacionFallidaError, ProhibidoError
from app.domain.ports.administracion_usuarios import AdministradorUsuarios
from app.domain.ports.auditoria import AuditoriaRepository
from app.domain.ports.membresias import MembresiaRepository
from app.domain.ports.notificador import NotificadorCorreo
from app.domain.ports.perfiles import PerfilRepository
from app.domain.services.credenciales import generar_contrasena_temporal

ACCION_CREDENCIAL_REENVIADA = "usuario.credencial_reenviada"


@dataclass(frozen=True)
class ReenviarCredencial:
    """Genera una credencial nueva y la vuelve a enviar."""

    perfiles: PerfilRepository
    membresias: MembresiaRepository
    administrador: AdministradorUsuarios
    notificador: NotificadorCorreo
    auditoria: AuditoriaRepository

    async def ejecutar(
        self,
        cmd: ReenviarCredencialCommand,
        ctx: AuditContext,
    ) -> UsuarioDTO:
        """El usuario, con la credencial nueva.

        403 sin el permiso o sobre un usuario de otra organizacion, 404 si el
        usuario no existe.
        """
        ctx.exige(PERMISO_GESTIONAR_USUARIOS)
        organizacion_id = organizacion_del_actor(ctx)

        membresia = await self.membresias.buscar(organizacion_id, cmd.usuario_id)
        if membresia is None:
            if await self.administrador.existe(cmd.usuario_id):
                raise ProhibidoError("The user belongs to another organization")
            raise NoEncontradoError("The user does not exist in this organization")

        perfil = await self.perfiles.obtener(cmd.usuario_id)
        if perfil is None:
            raise NoEncontradoError("The user does not exist in this organization")

        # La credencial nueva invalida la anterior (EC-06).
        contrasena_temporal = generar_contrasena_temporal()
        await self.administrador.establecer_contrasena(cmd.usuario_id, contrasena_temporal)
        await self.perfiles.marcar_debe_cambiar_contrasena(cmd.usuario_id)

        enlace = await self.administrador.enlace_de_confirmacion(perfil.correo)
        try:
            await self.notificador.enviar_credencial_temporal(
                perfil.correo,
                contrasena_temporal,
                enlace,
            )
        except Exception as exc:
            raise NotificacionFallidaError() from exc

        await self.auditoria.registrar(
            EventoAuditoria(
                actor=ctx.nombre or str(ctx.usuario_id),
                accion=ctx.accion or ACCION_CREDENCIAL_REENVIADA,
                entidad="usuario",
                usuario_id=ctx.usuario_id,
                entidad_id=cmd.usuario_id,
                organizacion_id=ctx.organizacion_id,
                detalles={"correo": perfil.correo},
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )

        return usuario_a_dto(
            replace(perfil, debe_cambiar_contrasena=True),
            membresia,
        )
