"""Caso de uso: resolver los permisos efectivos del usuario autenticado.

El permiso se resuelve **una vez por peticion** y vive en el contexto de
auditoria. El caso de uso no decide nada: pregunta a la base y devuelve el
conjunto.

Tres casos devuelven el conjunto **vacio**, y los tres se responden igual
(403):

- El usuario esta desactivado: la desactivacion es una fila mas fuerte que
  el permiso (suposicion 4 de la HU-02).
- El usuario no pertenece a ninguna organizacion.
- El rol de `organizaciones_miembros` no existe en el catalogo (SP-04).

**El rol sale siempre de `organizaciones_miembros`**, nunca del cuerpo de la
peticion ni de un header (CA-06).
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.audit.contexto import AuditContext
from app.application.dto.catalogo import PermisosDTO
from app.domain.errors import ProhibidoError
from app.domain.ports.permisos import PermisosRepository
from app.domain.services.permisos import Permisos


@dataclass(frozen=True)
class ObtenerPermisos:
    """Resuelve el conjunto de permisos efectivos del actor."""

    permisos: PermisosRepository

    async def ejecutar(self, ctx: AuditContext) -> Permisos:
        """Los permisos efectivos, o el conjunto vacio.

        Sin organizacion no hay permisos de organizacion: el conjunto vacio
        es la respuesta, y la comprobacion del permiso (que es la que produce
        el 403) la hace el caso de uso que necesita el permiso.
        """
        if ctx.organizacion_id is None:
            return Permisos.vacios()

        return Permisos(await self.permisos.efectivos())


@dataclass(frozen=True)
class ConsultarPermisos:
    """Los permisos efectivos del usuario autenticado, para la interfaz.

    Vienen del contexto, que ya los resolvio **una vez por peticion**. El
    permiso no se pide en la peticion: se resuelve (CA-06).
    """

    async def ejecutar(self, ctx: AuditContext) -> PermisosDTO:
        """El conjunto de permisos del actor.

        Sin organizacion no hay permisos de organizacion, y la respuesta lo
        dice: 403 con el motivo (SP-02). Un usuario desactivado tampoco
        llega aqui: no tiene perfil, y el guard lo rechaza antes (SP-03).
        """
        if ctx.organizacion_id is None:
            raise ProhibidoError("El usuario no pertenece a ninguna organizacion")
        return PermisosDTO(permisos=tuple(sorted(ctx.permisos.concedidos)))
