"""Router de los miembros de la organizacion.

Lo que hay:

- `GET /api/v1/usuarios/{usuario_id}`: el perfil de un miembro.

El caso de uso comprueba el permiso **antes** de consultar la fila, y la
fila que no aparece (otra organizacion) es 404: ese es el mecanismo de
ADR-30, validado contra `perfiles`, que es el recurso con RLS por
organizacion que ya existe (HU-02, CA-04, CA-04b, CA-10 y CA-11).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from app.adapters.http.deps import caso_obtener_miembro, contexto_auditoria
from app.adapters.http.responses import Respuesta
from app.adapters.http.schemas.auth import PerfilResource
from app.application.audit.contexto import AuditContext
from app.application.use_cases.obtener_miembro import ObtenerMiembro

router = APIRouter(prefix="/api/v1/usuarios", tags=["usuarios"])


@router.get("/{usuario_id}", response_model=Respuesta[PerfilResource])
async def obtener_miembro(
    usuario_id: UUID,
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerMiembro = Depends(caso_obtener_miembro),
) -> Respuesta[PerfilResource]:
    """El perfil de un miembro de la organizacion.

    Exige `usuarios.gestionar`: sin el, la respuesta es 403 y la fila ni se
    consulta. Con el permiso pero sin fila visible (otra organizacion), la
    respuesta es 404.
    """
    perfil = await caso.ejecutar(usuario_id, ctx)
    return Respuesta.ok(data=PerfilResource.from_model(perfil), mensaje="Perfil consultado")
