"""Caso de uso: consultar el catalogo de roles y permisos.

Es el caso de uso de `GET /api/v1/roles`. Devuelve **dos** cosas:

1. El catalogo: los roles y los permisos que cada uno tiene concedidos. Es
   lo que la pantalla de administracion pinta.
2. Los **permisos efectivos** del usuario autenticado: lo que el usuario
   puede hacer hoy. No sale de la peticion ni de un header: sale de
   `organizaciones_miembros` (CA-06).

**Supuesto explicito.** Este caso de uso exige `organizacion.gestionar`, que
es el permiso que la HU-02 (seccion 7.3) asigna a la pantalla de
administracion. Si el cliente discrepa, se anota en
`docs/DECISIONES-PENDIENTES.md`: la escritura del catalogo exige
`usuarios.gestionar` (ver `gestionar_roles.py`), y leerlo y escribirlo con
permisos distintos es una decision, no un descuido.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.audit.contexto import AuditContext
from app.application.dto.catalogo import CatalogoDTO, RolDTO
from app.domain.ports.catalogo_roles import CatalogoRolesRepository

# El permiso que exige la lectura del catalogo (supuesto explicito).
PERMISO_VER_CATALOGO = "organizacion.gestionar"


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
        ctx.exige(PERMISO_VER_CATALOGO)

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
