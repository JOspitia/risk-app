"""Casos de uso: gestionar el catalogo de roles.

Tres operaciones: **crear**, **modificar** y **eliminar** un rol. Las tres
tienen las mismas reglas:

1. **El permiso se comprueba en el caso de uso**, no en el router (CA-03), y
   se comprueba **antes** de consultar la fila (ADR-30): si falta, la
   respuesta es 403 sin haber consultado nada.
2. **Los roles del sistema son intocables** (CA-09, SP-05, SP-06): un rol con
   `is_system = true` no se modifica ni se elimina. Se cambian con una
   migracion, no con un click.
3. **El rol y su matriz se escriben juntos o no se escriben**: la escritura
   es una operacion atomica de la base, no tres peticiones.

**Supuesto explicito.** Las tres operaciones exigen el permiso
`usuarios.gestionar`: es el permiso de administracion que ya existe en la
matriz. Si el cliente discrepa, se anota en `docs/DECISIONES-PENDIENTES.md`.

La lectura del catalogo exige otro permiso, `organizacion.gestionar`: ver
`consultar_catalogo.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.application.audit.contexto import AuditContext
from app.application.dto.catalogo import ActualizarRolCommand, CrearRolCommand, RolDTO
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.entities.rol import Rol
from app.domain.errors import NoEncontradoError, RolDeSistemaError
from app.domain.ports.auditoria import AuditoriaRepository
from app.domain.ports.catalogo_roles import CatalogoRolesRepository

# El permiso que exige la escritura del catalogo (supuesto explicito).
PERMISO_GESTIONAR_ROLES = "usuarios.gestionar"

ACCION_CREAR_ROL = "rol.creado"
ACCION_MODIFICAR_ROL = "rol.modificado"
ACCION_ELIMINAR_ROL = "rol.eliminado"


async def _registrar(
    auditoria: AuditoriaRepository,
    accion: str,
    clave: str,
    permisos: Sequence[str],
    ctx: AuditContext,
) -> None:
    """Deja el cambio del catalogo en la bitacora.

    Cambiar la matriz cambia lo que todo el mundo puede hacer: eso es un
    hecho que queda registrado, con el actor.
    """
    await auditoria.registrar(
        EventoAuditoria(
            actor=ctx.nombre or str(ctx.usuario_id),
            accion=ctx.accion or accion,
            entidad="rol",
            usuario_id=ctx.usuario_id,
            organizacion_id=ctx.organizacion_id,
            detalles={"clave": clave, "permisos": list(permisos)},
            ip=ctx.ip,
            user_agent=ctx.user_agent,
        ),
    )


@dataclass(frozen=True)
class CrearRol:
    """Crea un rol del catalogo y lo deja en la matriz."""

    catalogo: CatalogoRolesRepository
    auditoria: AuditoriaRepository

    async def ejecutar(self, cmd: CrearRolCommand, ctx: AuditContext) -> RolDTO:
        """El rol creado.

        Si la clave ya existe, la base responde 409 (SP-07). El rol creado
        nunca es un rol del sistema: esos vienen con el sistema.
        """
        ctx.exige(PERMISO_GESTIONAR_ROLES)

        rol = Rol(
            clave=cmd.clave,
            nombre=cmd.nombre,
            descripcion=cmd.descripcion,
            is_system=False,
            permisos=tuple(sorted(cmd.permisos)),
        )
        await self.catalogo.crear(rol)
        await _registrar(self.auditoria, ACCION_CREAR_ROL, rol.clave, rol.permisos, ctx)

        return _a_dto(rol)


@dataclass(frozen=True)
class ActualizarRol:
    """Modifica un rol del catalogo: su nombre o su matriz de permisos."""

    catalogo: CatalogoRolesRepository
    auditoria: AuditoriaRepository

    async def ejecutar(self, cmd: ActualizarRolCommand, ctx: AuditContext) -> RolDTO:
        """El rol, ya modificado.

        Un rol que no existe es 404: el permiso estaba, pero la fila no
        aparecio. Un rol del sistema es 422 (SP-05).
        """
        ctx.exige(PERMISO_GESTIONAR_ROLES)

        actual = await self.catalogo.obtener(cmd.clave)
        if actual is None:
            raise NoEncontradoError(f"El rol '{cmd.clave}' no existe")
        if actual.es_de_sistema:
            raise RolDeSistemaError(clave=cmd.clave)

        rol = Rol(
            clave=actual.clave,
            nombre=cmd.nombre if cmd.nombre is not None else actual.nombre,
            descripcion=(
                cmd.descripcion if cmd.descripcion is not None else actual.descripcion
            ),
            is_system=actual.is_system,
            permisos=(
                tuple(sorted(cmd.permisos))
                if cmd.permisos is not None
                else tuple(sorted(actual.permisos))
            ),
        )
        await self.catalogo.actualizar(rol)
        await _registrar(self.auditoria, ACCION_MODIFICAR_ROL, rol.clave, rol.permisos, ctx)

        return _a_dto(rol)


@dataclass(frozen=True)
class EliminarRol:
    """Elimina un rol del catalogo."""

    catalogo: CatalogoRolesRepository
    auditoria: AuditoriaRepository

    async def ejecutar(self, clave: str, ctx: AuditContext) -> RolDTO:
        """El rol eliminado.

        Un rol que no existe es 404. Un rol del sistema es 422 (SP-06).
        """
        ctx.exige(PERMISO_GESTIONAR_ROLES)

        actual = await self.catalogo.obtener(clave)
        if actual is None:
            raise NoEncontradoError(f"El rol '{clave}' no existe")
        if actual.es_de_sistema:
            raise RolDeSistemaError(clave=clave)

        await self.catalogo.eliminar(clave)
        await _registrar(
            self.auditoria,
            ACCION_ELIMINAR_ROL,
            actual.clave,
            actual.permisos,
            ctx,
        )
        return _a_dto(actual)


def _a_dto(rol: Rol) -> RolDTO:
    """La entidad de dominio, al DTO de salida."""
    return RolDTO(
        clave=rol.clave,
        nombre=rol.nombre,
        descripcion=rol.descripcion,
        is_system=rol.is_system,
        permisos=tuple(sorted(rol.permisos)),
    )
