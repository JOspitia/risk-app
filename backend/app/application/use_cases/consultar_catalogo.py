"""Caso de uso: consultar el catalogo de roles y permisos.

Es el caso de uso de `GET /api/v1/roles`. Devuelve **dos** cosas:

1. El catalogo: los roles y los permisos que cada uno tiene concedidos. Es
   lo que la pantalla de administracion pinta.
2. Los **permisos efectivos** del usuario autenticado: lo que el usuario
   puede hacer hoy. No sale de la peticion ni de un header: sale de
   `organizaciones_miembros` (CA-06).

**Supuesto explicito.** Este caso de uso lo pueden hacer **dos** roles
distintos, asi que basta con **uno** de los dos permisos:

- `organizacion.gestionar`, que es el permiso que la HU-02 (seccion 7.3) asigna a
  la pantalla de administracion, para ver la matriz.
- `usuarios.gestionar`, que necesita **leer** el catalogo para **asignar** un rol
  al crear o al modificar un usuario. Sin esto, quien administra usuarios no
  puede asignar un rol que todavia no tiene miembros.

Que la escritura del catalogo exija `usuarios.gestionar` (ver
`gestionar_roles.py`) y su lectura admita cualquiera de los dos sigue siendo una
decision, no un descuido: se anota en `docs/DECISIONES-PENDIENTES.md`.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.audit.contexto import AuditContext
from app.application.dto.catalogo import CatalogoDTO, RolDTO
from app.domain.ports.catalogo_roles import CatalogoRolesRepository

# Los permisos que permiten leer el catalogo (supuesto explicito).
PERMISO_VER_CATALOGO = "organizacion.gestionar"
PERMISO_ASIGNAR_ROL = "usuarios.gestionar"


@dataclass(frozen=True)
class ConsultarCatalogo:
    """Devuelve el catalogo de roles y los permisos efectivos del actor."""

    catalogo: CatalogoRolesRepository

    async def ejecutar(self, ctx: AuditContext) -> CatalogoDTO:
        """El catalogo, con los permisos efectivos del actor.

        El permiso se comprueba **en el caso de uso**, no en el router
        (CA-03). Y se comprueba **antes** de leer el catalogo: si falta, la
        respuesta es 403 sin haber consultado nada.
        """
        ctx.exige_alguno(PERMISO_VER_CATALOGO, PERMISO_ASIGNAR_ROL)

        roles = await self.catalogo.listar()
        return CatalogoDTO(
            roles=tuple(
                RolDTO(
                    clave=rol.clave,
                    nombre=rol.nombre,
                    descripcion=rol.descripcion,
                    is_system=rol.is_system,
                    permisos=tuple(sorted(rol.permisos)),
                )
                for rol in roles
            ),
            permisos_efectivos=tuple(sorted(ctx.permisos.concedidos)),
        )
