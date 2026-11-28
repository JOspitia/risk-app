"""Caso de uso: crear un usuario de la organizacion.

Es el caso de uso de `POST /api/v1/usuarios`. Su regla propia es el **orden**
de las operaciones, y ese orden es lo que hace que el flujo no deje cuentas
huerfanas (SP-08 de la HU-03):

1. **El permiso se comprueba primero**: sin `usuarios.gestionar` la respuesta
   es 403 y no se crea nada (CA-06, SP-01).
2. **La organizacion es la del actor**: la que viene en el cuerpo solo se
   contrasta, no se acepta (SP-07, CE-02).
3. **El rol se valida contra la matriz antes de crear nada**: un rol que no
   existe es 422 y el usuario **no** se crea (SP-06).
4. **La contrasena temporal se genera con `secrets`**: la elige el sistema,
   nunca el administrador (CA-03).
5. **La cuenta se crea en Supabase Auth** y, si el correo ya esta en uso, es
   409 y no se crea nada (CA-07, SP-02, SP-03, SP-14).
6. **El perfil y la membresia se registran** con la credencial del actor: RLS
   es quien autoriza la escritura, y el permiso ya se comprobo.
7. **El correo se envia**. Si el proveedor falla, la cuenta **queda creada** y
   la respuesta lo dice con precision, para que el administrador reenvie la
   credencial (SP-08, CA-14).

**La contrasena nunca sale del servidor.** Se descarta en cuanto se envia el
correo, y la respuesta no la lleva (CA-02).
"""

from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
from uuid import UUID

from app.application.audit.contexto import AuditContext
from app.application.dto.usuario import CrearUsuarioCommand, UsuarioDTO, usuario_a_dto
from app.application.use_cases.administracion_usuarios import (
    PERMISO_GESTIONAR_USUARIOS,
    organizacion_del_actor,
)
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.entities.perfil import Perfil
from app.domain.errors import (
    NotificacionFallidaError,
    ProhibidoError,
    RolDesconocidoError,
)
from app.domain.ports.administracion_usuarios import AdministradorUsuarios
from app.domain.ports.auditoria import AuditoriaRepository
from app.domain.ports.catalogo_roles import CatalogoRolesRepository
from app.domain.ports.membresias import MembresiaRepository
from app.domain.ports.notificador import NotificadorCorreo
from app.domain.ports.perfiles import PerfilRepository
from app.domain.services.credenciales import generar_contrasena_temporal
from app.domain.services.usuarios import componer_nombre_completo, normalizar_correo

ACCION_USUARIO_CREADO = "usuario.creado"


@dataclass(frozen=True)
class CrearUsuario:
    """Crea la cuenta, el perfil, la membresia y envia la credencial."""

    perfiles: PerfilRepository
    membresias: MembresiaRepository
    catalogo: CatalogoRolesRepository
    administrador: AdministradorUsuarios
    notificador: NotificadorCorreo
    auditoria: AuditoriaRepository

    async def ejecutar(self, cmd: CrearUsuarioCommand, ctx: AuditContext) -> UsuarioDTO:
        """El usuario creado.

        403 sin el permiso, 422 con un rol que no existe, 409 con un correo
        que ya esta en uso y 500 si el correo no pudo enviarse (la cuenta
        queda creada).
        """
        ctx.exige(PERMISO_GESTIONAR_USUARIOS)
        organizacion_id = organizacion_del_actor(ctx)

        # 1. La organizacion la determina el actor, no el cuerpo.
        if cmd.organizacion_id != organizacion_id:
            raise ProhibidoError(
                "Solo se pueden crear usuarios en la organizacion del administrador",
            )

        # 2. El rol tiene que existir en la matriz. Se comprueba **antes** de
        #    crear nada: un rol desconocido no deja cuentas a medias (SP-06).
        rol = await self.catalogo.obtener(cmd.rol)
        if rol is None:
            raise RolDesconocidoError(clave=cmd.rol)

        correo = normalizar_correo(cmd.correo)

        # 3. La credencial de un solo uso la elige el sistema (CA-03).
        contrasena_temporal = generar_contrasena_temporal()

        # 4. La cuenta en el proveedor de identidad. Si el correo ya esta en
        #    uso, el adaptador levanta `CorreoDuplicadoError` (409).
        usuario_id = await self.administrador.crear(correo, contrasena_temporal)

        # 5. El perfil y la membresia. Si esto falla, la cuenta se borra: una
        #    cuenta sin perfil no puede hacer nada, y dejarla seria una
        #    cuenta huerfana.
        perfil = Perfil(
            id=usuario_id,
            nombres=cmd.nombres,
            apellido_1=cmd.apellido_1,
            apellido_2=cmd.apellido_2,
            display_name=componer_nombre_completo(
                cmd.nombres,
                cmd.apellido_1,
                cmd.apellido_2,
            ),
            correo=correo,
            rol=rol.clave,
            organizacion_id=organizacion_id,
            debe_cambiar_contrasena=True,
            activo=True,
        )
        try:
            await self.perfiles.registrar(perfil)
            await self.membresias.registrar(organizacion_id, usuario_id, rol.clave)
        except Exception:
            await self._descartar_cuenta(usuario_id)
            raise

        # 6. El enlace con el que el usuario confirma su clave.
        enlace = await self.administrador.enlace_de_confirmacion(correo)

        # 7. El correo. Si falla, la cuenta **queda creada** (SP-08).
        try:
            await self.notificador.enviar_credencial_temporal(
                correo,
                contrasena_temporal,
                enlace,
            )
        except Exception as exc:
            await self._registrar_alta(perfil, rol.clave, ctx)
            raise NotificacionFallidaError() from exc

        await self._registrar_alta(perfil, rol.clave, ctx)

        return usuario_a_dto(perfil, None)

    async def _descartar_cuenta(self, usuario_id: UUID) -> None:
        """Borra la cuenta que se creo sin perfil.

        El fallo del borrado no puede tapar el error original: por eso se
        descarta y se deja que continue el error de verdad.
        """
        with suppress(Exception):
            await self.administrador.eliminar(usuario_id)

    async def _registrar_alta(self, perfil: Perfil, rol: str, ctx: AuditContext) -> None:
        """Deja el alta en la bitacora, con el actor y el usuario afectado.

        La bitacora dice **quien** creo a **quien**: el actor va en
        `usuario_id` y el usuario afectado en `entidad_id` (CA-13).
        """
        await self.auditoria.registrar(
            EventoAuditoria(
                actor=ctx.nombre or str(ctx.usuario_id),
                accion=ctx.accion or ACCION_USUARIO_CREADO,
                entidad="usuario",
                usuario_id=ctx.usuario_id,
                entidad_id=perfil.id,
                organizacion_id=ctx.organizacion_id,
                detalles={"correo": perfil.correo, "rol": rol},
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
