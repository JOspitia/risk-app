"""Piezas compartidas por los casos de uso de administracion de usuarios.

Los cuatro casos de uso (crear, listar, modificar y reenviar la credencial)
comparten tres reglas, y esas reglas viven aqui para que no esten repetidas
en cuatro sitios:

1. **El permiso** es `usuarios.gestionar`, y se comprueba en el caso de uso,
   antes de consultar nada (ADR-30).
2. **La organizacion** es la del actor: la que decide quien puede ver y
   modificar a quien (SP-07, CE-02).
3. **Administrador** es un rol que concede `usuarios.gestionar`, no un rol con
   nombre concreto: asi el proyecto puede tener los roles que quiera sin que
   estas reglas cambien (PP-04).
"""

from __future__ import annotations

from uuid import UUID

from app.application.audit.contexto import AuditContext
from app.domain.errors import ProhibidoError
from app.domain.ports.catalogo_roles import CatalogoRolesRepository
from app.domain.ports.membresias import MembresiaRepository
from app.domain.ports.perfiles import PerfilRepository

# El permiso que exige toda la administracion de usuarios.
PERMISO_GESTIONAR_USUARIOS = "usuarios.gestionar"


def organizacion_del_actor(ctx: AuditContext) -> UUID:
    """La organizacion efectiva del actor.

    `ctx.exige` ya levanta `ProhibidoError` cuando no hay organizacion; esta
    funcion existe para que el resto del caso de uso trabajo con un `UUID` y
    no con un opcional.
    """
    if ctx.organizacion_id is None:
        raise ProhibidoError("El usuario no pertenece a ninguna organizacion")
    return ctx.organizacion_id


async def roles_de_administrador(catalogo: CatalogoRolesRepository) -> frozenset[str]:
    """Los roles que conceden el permiso de administrar usuarios.

    Se resuelve con la **matriz**, no con una lista de nombres: `admin` es el
    rol del sistema, pero el proyecto admite roles propios (PP-04) y la
    regla tiene que seguir valiendo.
    """
    roles = await catalogo.listar()
    return frozenset(
        rol.clave for rol in roles if PERMISO_GESTIONAR_USUARIOS in rol.permisos
    )


async def contar_administradores_activos(
    perfiles: PerfilRepository,
    membresias: MembresiaRepository,
    catalogo: CatalogoRolesRepository,
    organizacion_id: UUID,
) -> int:
    """Cuantos administradores activos tiene la organizacion.

    Un administrador que esta **desactivado** no cuenta: la cuenta no puede
    operar, y dejar la organizacion sin quien la administre no es
    administrar (SP-09).
    """
    claves = await roles_de_administrador(catalogo)
    if not claves:
        return 0

    miembros = [
        membresia
        for membresia in await membresias.listar(organizacion_id)
        if membresia.rol in claves
    ]
    if not miembros:
        return 0

    perfiles_de_miembros = await perfiles.listar(
        [membresia.usuario_id for membresia in miembros]
    )
    return sum(1 for perfil in perfiles_de_miembros if perfil.activo)
