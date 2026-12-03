"""HTTP routes for reanalysis with the active template (HU-10, T3).

Three routes, all scoped to the actor's document:

- `POST /{id}/reanalyze`: opens the reanalysis job.
- `GET /{id}/reanalyze`: reports whether reanalysis is available and why not (CA-04).
- `GET /{id}/comparison`: compares risks (CA-12).

The router **makes no decisions**: it calls the use case and maps the DTO to
the resource. The use case checks the permission (`SKILL.md` 9.1).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.adapters.http.deps import (
    caso_abrir_reanalisis,
    caso_compare_analyses,
    caso_consultar_estado_reanalisis,
    contexto_auditoria,
    requiere_perfil,
)
from app.adapters.http.responses import Respuesta, marca_de_tiempo
from app.adapters.http.schemas.reanalysis import (
    ComparacionResource,
    EstadoReanalisisResource,
    ReanalisisResource,
)
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.reanalysis import (
    CompareDocumentAnalyses,
    OpenReanalysis,
    QueryReanalysisStatus,
)

router = APIRouter(prefix="/api/v1/documents", tags=["reanalisis"])


@router.post(
    "/{document_id}/reanalyze",
    response_model=Respuesta[ReanalisisResource],
    status_code=status.HTTP_201_CREATED,
)
async def abrir_reanalisis(
    document_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: OpenReanalysis = Depends(caso_abrir_reanalisis),
) -> Respuesta[ReanalisisResource]:
    """Request reanalysis of the document with the active template.

    The file is not sent: the browser downloads the PDF from the private
    bucket (CA-01). This route only opens the job (CA-03).
    """
    result = await caso.execute(document_id, ctx)
    return Respuesta.ok(
        ReanalisisResource.from_dto(result),
        message="Reanalysis requested",
    )


@router.get(
    "/{document_id}/reanalyze",
    response_model=Respuesta[EstadoReanalisisResource],
)
async def consultar_estado_reanalisis(
    document_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: QueryReanalysisStatus = Depends(caso_consultar_estado_reanalisis),
) -> Respuesta[EstadoReanalisisResource]:
    """Report whether the document can be reanalyzed, and why not.

    The UI checks this endpoint before **offering** the action: if the
    template has not changed, the action is not offered (CA-04).
    """
    result = await caso.execute(document_id, ctx)
    return Respuesta.ok(
        EstadoReanalisisResource.from_dto(result),
        message="Reanalysis status retrieved",
    )


@router.get(
    "/{document_id}/comparison",
    response_model=Respuesta[ComparacionResource],
)
async def comparar_analisis(
    document_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: CompareDocumentAnalyses = Depends(caso_compare_analyses),
) -> Respuesta[ComparacionResource]:
    """Compare the current analysis with the previous one.

    If the document has no previous analysis to compare with, there is
    nothing to return: the response has a null `data` field.
    """
    result = await caso.execute(document_id, ctx)
    if result is None:
        return Respuesta[ComparacionResource](
            success=True,
            message="The document has no previous analysis to compare with",
            data=None,
            errors=None,
            timestamp=marca_de_tiempo(),
        )
    return Respuesta.ok(
        ComparacionResource.from_dto(result),
        message="Comparison retrieved",
    )
