"""Rutas HTTP del reanálisis con la plantilla vigente (HU-10, T3).

Tres rutas, todas sobre el documento del actor:

- `POST /{id}/reanalisis`: abre el trabajo de reanálisis.
- `GET /{id}/reanalisis`: dice si se puede y por que no (CA-04).
- `GET /{id}/comparacion`: la comparacion por riesgo (CA-12).

El router **no decide nada**: llama al caso de uso y mapea el DTO al
recurso. El permiso se comprueba en el caso de uso (`SKILL.md` 9.1).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.adapters.http.deps import (
    caso_abrir_reanalisis,
    caso_comparar_analisis,
    caso_consultar_estado_reanalisis,
    contexto_auditoria,
    requiere_perfil,
)
from app.adapters.http.responses import Respuesta, marca_de_tiempo
from app.adapters.http.schemas.reanalisis import (
    ComparacionResource,
    EstadoReanalisisResource,
    ReanalisisResource,
)
from app.application.audit.contexto import AuditContext
from app.application.dto.perfil import PerfilDTO
from app.application.use_cases.reanalisis import (
    AbrirReanalisis,
    CompararAnalisisDocumento,
    ConsultarEstadoReanalisis,
)

router = APIRouter(prefix="/api/v1/documentos", tags=["reanalisis"])


@router.post(
    "/{documento_id}/reanalisis",
    response_model=Respuesta[ReanalisisResource],
    status_code=status.HTTP_201_CREATED,
)
async def abrir_reanalisis(
    documento_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: AbrirReanalisis = Depends(caso_abrir_reanalisis),
) -> Respuesta[ReanalisisResource]:
    """Pide el reanálisis del documento con la plantilla vigente.

    No pide el archivo: el PDF se descarga del bucket privado en el
    navegador (CA-01). Aqui solo se abre el trabajo (CA-03).
    """
    resultado = await caso.ejecutar(documento_id, ctx)
    return Respuesta.ok(
        ReanalisisResource.desde_dto(resultado),
        mensaje="Reanálisis solicitado",
    )


@router.get(
    "/{documento_id}/reanalisis",
    response_model=Respuesta[EstadoReanalisisResource],
)
async def consultar_estado_reanalisis(
    documento_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ConsultarEstadoReanalisis = Depends(caso_consultar_estado_reanalisis),
) -> Respuesta[EstadoReanalisisResource]:
    """Dice si el documento se puede reanalizar, y por que no.

    Es la lectura que la UI consulta para **ofrecer** la accion: si la
    plantilla no cambio, la accion no se ofrece (CA-04).
    """
    resultado = await caso.ejecutar(documento_id, ctx)
    return Respuesta.ok(
        EstadoReanalisisResource.desde_dto(resultado),
        mensaje="Estado del reanálisis consultado",
    )


@router.get(
    "/{documento_id}/comparacion",
    response_model=Respuesta[ComparacionResource],
)
async def comparar_analisis(
    documento_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: CompararAnalisisDocumento = Depends(caso_comparar_analisis),
) -> Respuesta[ComparacionResource]:
    """La comparacion entre el analisis vigente y el anterior.

    Si el documento no tiene analisis anterior con el cual comparar, no
    hay nada que devolver: la respuesta viene con `data` nulo.
    """
    resultado = await caso.ejecutar(documento_id, ctx)
    if resultado is None:
        return Respuesta[ComparacionResource](
            success=True,
            message="El documento no tiene un análisis anterior con el cual comparar",
            data=None,
            errors=None,
            timestamp=marca_de_tiempo(),
        )
    return Respuesta.ok(
        ComparacionResource.desde_dto(resultado),
        mensaje="Comparación consultada",
    )
