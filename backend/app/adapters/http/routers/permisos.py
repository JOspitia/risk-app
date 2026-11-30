"""Router de los permisos efectivos del usuario.

Lo que hay:

- `GET /api/v1/permisos`: los permisos que el usuario autenticado tiene de
  verdad, en su organizacion activa.

No exige ningun permiso en particular: son **los suyos**. Un usuario
desactivado no tiene perfil y recibe 403, como en el resto de las rutas
(SP-03).

Los permisos se resuelven **una vez por peticion**, en el middleware, y
viajan en el `AuditContext`. El rol sale de `organizaciones_miembros`: ni un
parametro de la query ni un header lo cambian (CA-06).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.adapters.http.deps import caso_consultar_permisos, contexto_auditoria, requiere_perfil
from app.adapters.http.responses import Respuesta
from app.adapters.http.schemas.roles import PermisosResource
from app.application.audit.contexto import AuditContext
from app.application.dto.perfil import PerfilDTO
from app.application.use_cases.obtener_permisos import ConsultarPermisos

router = APIRouter(prefix="/api/v1/permisos", tags=["permisos"])


@router.get("", response_model=Respuesta[PermisosResource])
async def consultar_permisos(
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ConsultarPermisos = Depends(caso_consultar_permisos),
) -> Respuesta[PermisosResource]:
    """Los permisos efectivos del usuario autenticado.

    No exige ningun permiso en particular: son **los suyos**. Un usuario
    desactivado no tiene perfil y recibe 403, como en el resto de las rutas
    (SP-03).
    """
    permisos = await caso.ejecutar(ctx)
    return Respuesta.ok(
        data=PermisosResource.from_model(permisos),
        mensaje="Permissions retrieved",
    )
