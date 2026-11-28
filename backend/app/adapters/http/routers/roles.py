"""Router del catalogo de roles.

Lo que hay:

- `GET /api/v1/roles`: el catalogo de roles y permisos, con los permisos
  efectivos del usuario autenticado.
- `POST /api/v1/roles`: un rol nuevo en el catalogo.
- `PATCH /api/v1/roles/{clave}`: el nombre o la matriz de permisos de un rol.
- `DELETE /api/v1/roles/{clave}`: un rol del catalogo.

Los permisos efectivos del usuario van en `/api/v1/permisos`, que es otro
router.

**El router no decide permisos.** Cada caso de uso comprueba el suyo, en el
caso de uso (CA-03): el router solo orquesta y elige el status.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.adapters.http.deps import (
    caso_actualizar_rol,
    caso_consultar_catalogo,
    caso_crear_rol,
    caso_eliminar_rol,
    contexto_auditoria,
    contexto_de_creacion_rol,
    contexto_de_eliminacion_rol,
    contexto_de_modificacion_rol,
)
from app.adapters.http.responses import Respuesta
from app.adapters.http.schemas.roles import (
    ActualizarRolRequest,
    CatalogoResource,
    CrearRolRequest,
    RolResource,
)
from app.application.audit.contexto import AuditContext
from app.application.dto.catalogo import ActualizarRolCommand, CrearRolCommand
from app.application.use_cases.consultar_catalogo import ConsultarCatalogo
from app.application.use_cases.gestionar_roles import ActualizarRol, CrearRol, EliminarRol

router = APIRouter(prefix="/api/v1/roles", tags=["roles"])


@router.get("", response_model=Respuesta[CatalogoResource])
async def consultar_catalogo(
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ConsultarCatalogo = Depends(caso_consultar_catalogo),
) -> Respuesta[CatalogoResource]:
    """El catalogo de roles, con los permisos efectivos del usuario.

    Exige `organizacion.gestionar` o `usuarios.gestionar`: sin ninguno de los
    dos, la respuesta es 403.
    """
    catalogo = await caso.ejecutar(ctx)
    return Respuesta.ok(
        data=CatalogoResource.from_model(catalogo),
        mensaje="Catalogo consultado",
    )


@router.post("", response_model=Respuesta[RolResource], status_code=status.HTTP_201_CREATED)
async def crear_rol(
    cmd: CrearRolRequest,
    ctx: AuditContext = Depends(contexto_de_creacion_rol),
    caso: CrearRol = Depends(caso_crear_rol),
) -> Respuesta[RolResource]:
    """Crea un rol del catalogo.

    Exige `usuarios.gestionar`. Si la clave ya existe, la respuesta es 409
    (SP-07). Los roles del sistema no se crean aqui: vienen con el sistema.
    """
    rol = await caso.ejecutar(
        CrearRolCommand(
            clave=cmd.clave,
            nombre=cmd.nombre,
            descripcion=cmd.descripcion,
            permisos=tuple(cmd.permisos),
        ),
        ctx,
    )
    return Respuesta.ok(data=RolResource.from_model(rol), mensaje="Rol creado")


@router.patch("/{clave}", response_model=Respuesta[RolResource])
async def actualizar_rol(
    clave: str,
    cmd: ActualizarRolRequest,
    ctx: AuditContext = Depends(contexto_de_modificacion_rol),
    caso: ActualizarRol = Depends(caso_actualizar_rol),
) -> Respuesta[RolResource]:
    """Modifica un rol del catalogo: su nombre o su matriz de permisos.

    Exige `usuarios.gestionar`. Un rol del sistema es 422 (SP-05) y un rol
    que no existe es 404.
    """
    rol = await caso.ejecutar(
        ActualizarRolCommand(
            clave=clave,
            nombre=cmd.nombre,
            descripcion=cmd.descripcion,
            permisos=tuple(cmd.permisos) if cmd.permisos is not None else None,
        ),
        ctx,
    )
    return Respuesta.ok(data=RolResource.from_model(rol), mensaje="Rol modificado")


@router.delete("/{clave}", response_model=Respuesta[RolResource])
async def eliminar_rol(
    clave: str,
    ctx: AuditContext = Depends(contexto_de_eliminacion_rol),
    caso: EliminarRol = Depends(caso_eliminar_rol),
) -> Respuesta[RolResource]:
    """Elimina un rol del catalogo y su matriz de permisos.

    Exige `usuarios.gestionar`. Un rol del sistema es 422 (SP-06) y un rol
    que no existe es 404.
    """
    rol = await caso.ejecutar(clave, ctx)
    return Respuesta.ok(data=RolResource.from_model(rol), mensaje="Rol eliminado")
