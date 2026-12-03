"""HTTP routes for direct upload, confirmation, download, and analysis."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.adapters.http.deps import (
    caso_confirmar_archivo,
    caso_descargar_archivo,
    caso_eliminar_documento,
    caso_listar_documentos,
    caso_obtener_analisis,
    caso_obtener_bloques,
    caso_obtener_documento,
    caso_registrar_analisis,
    caso_registrar_documento,
    caso_verificar_reintento_documento,
    contexto_auditoria,
    requiere_perfil,
)
from app.adapters.http.responses import Respuesta, RespuestaPaginada
from app.adapters.http.schemas.documents import (
    AnalisisRegistradoResource,
    AnalisisResource,
    ArchivoConfirmadoResource,
    BloquesDocumentoResource,
    DescargaDocumentoResource,
    DocumentoDetalleResource,
    DocumentoRegistradoResource,
    PaginaDocumentosResource,
    RegistrarAnalisisRequest,
    RegistrarDocumentoRequest,
    VerificarReintentoRequest,
    VerificarReintentoResource,
)
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.documents import (
    ConfirmarArchivoDocumento,
    DescargarArchivoDocumento,
    EliminarDocumento,
    FiltrosListado,
    ListarDocumentos,
    ObtenerAnalisisDocumento,
    ObtenerBloquesDocumento,
    ObtenerDetalleDocumento,
    RegistrarAnalisis,
    RegistrarDocumento,
    VerificarReintentoDocumento,
)

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


@router.delete("/{document_id}", response_model=Respuesta[None])
async def eliminar_documento(
    document_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: EliminarDocumento = Depends(caso_eliminar_documento),
) -> Respuesta[None]:
    await caso.execute(document_id, ctx)
    return Respuesta.ok(None, message="Document and file deleted")


@router.post(
    "",
    response_model=Respuesta[DocumentoRegistradoResource],
    status_code=status.HTTP_201_CREATED,
)
async def registrar_documento(
    cmd: RegistrarDocumentoRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: RegistrarDocumento = Depends(caso_registrar_documento),
) -> Respuesta[DocumentoRegistradoResource]:
    result = await caso.execute(cmd.to_command(), ctx)
    return Respuesta.ok(
        DocumentoRegistradoResource.from_dto(result),
        message="Document registered. Upload the file to archive it.",
    )


@router.post(
    "/{document_id}/verify-retry",
    response_model=Respuesta[VerificarReintentoResource],
)
async def verificar_reintento_documento(
    document_id: UUID,
    cmd: VerificarReintentoRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: VerificarReintentoDocumento = Depends(caso_verificar_reintento_documento),
) -> Respuesta[VerificarReintentoResource]:
    result = await caso.execute(
        document_id,
        cmd.file_name,
        cmd.sha256,
        cmd.total_pages,
        cmd.size_bytes,
        cmd.mime_type,
        ctx,
    )
    return Respuesta.ok(
        VerificarReintentoResource.from_dto(result),
        message="Pending document metadata updated for retry",
    )


@router.post(
    "/{document_id}/file",
    response_model=Respuesta[ArchivoConfirmadoResource],
)
async def confirmar_archivo(
    document_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ConfirmarArchivoDocumento = Depends(caso_confirmar_archivo),
) -> Respuesta[ArchivoConfirmadoResource]:
    result = await caso.execute(document_id, ctx)
    return Respuesta.ok(
        ArchivoConfirmadoResource.from_dto(result),
        message="File archived successfully",
    )


@router.get(
    "/{document_id}/download",
    response_model=Respuesta[DescargaDocumentoResource],
)
async def descargar_archivo(
    document_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: DescargarArchivoDocumento = Depends(caso_descargar_archivo),
) -> Respuesta[DescargaDocumentoResource]:
    result = await caso.execute(document_id, ctx)
    return Respuesta.ok(
        DescargaDocumentoResource.from_dto(result),
        message="Download link generated",
    )


@router.get(
    "",
    response_model=RespuestaPaginada[PaginaDocumentosResource],
)
async def listar_documentos(
    page: int = Query(1, description="List page. Values are clamped, not rejected."),
    size: int = Query(20, description="Documents per page. Values are clamped to 100."),
    document_status: str = Query(
        "todos",
        alias="status",
        description="en_proceso | completado | error | interrumpido | todos",
    ),
    document_scope: str = Query(
        "mis_documentos",
        alias="scope",
        description="mis_documentos | organizacion",
    ),
    template_id: UUID | None = Query(None),
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarDocumentos = Depends(caso_listar_documentos),
) -> RespuestaPaginada[PaginaDocumentosResource]:
    """List documents visible to the requester.

    Scope is permission-controlled: requesting `organizacion` without
    `analyses.view_all` returns the requester's own list, not an error (SP-04).
    """
    result = await caso.execute(
        FiltrosListado(
            page=page,
            size=size,
            status=document_status,
            scope=document_scope,
            plantilla_id=template_id,
        ),
        ctx,
    )
    return RespuestaPaginada.ok_paginada(
        PaginaDocumentosResource.from_dto(result),
        page=result.page,
        size=result.size,
        total=result.total,
        message="Documents listed",
    )


@router.get(
    "/{document_id}",
    response_model=Respuesta[DocumentoDetalleResource],
)
async def obtener_documento(
    document_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerDetalleDocumento = Depends(caso_obtener_documento),
) -> Respuesta[DocumentoDetalleResource]:
    """Return a document's details, status, and progress."""
    result = await caso.execute(document_id, ctx)
    return Respuesta.ok(
        DocumentoDetalleResource.from_dto(result),
        message="Document retrieved",
    )


@router.get(
    "/{document_id}/analysis",
    response_model=Respuesta[AnalisisResource],
)
async def obtener_analisis(
    document_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerAnalisisDocumento = Depends(caso_obtener_analisis),
) -> Respuesta[AnalisisResource]:
    """Return the document analysis mapped through its DTO.

    If the document has no analysis yet, return 404, never an empty analysis
    (SP-11 and SP-12).
    """
    result = await caso.execute(document_id, ctx)
    return Respuesta.ok(
        AnalisisResource.from_dto(result),
        message="Analysis retrieved",
    )


@router.get(
    "/{document_id}/chunks",
    response_model=RespuestaPaginada[BloquesDocumentoResource],
)
async def obtener_bloques(
    document_id: UUID,
    page: int = Query(1, description="Pagina de bloques. Se recorta"),
    size: int = Query(20, description="Bloques por pagina. Se recorta a 100"),
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerBloquesDocumento = Depends(caso_obtener_bloques),
) -> RespuestaPaginada[BloquesDocumentoResource]:
    """Return document blocks and the page each item came from."""
    result = await caso.execute(document_id, page, size, ctx)
    return RespuestaPaginada.ok_paginada(
        BloquesDocumentoResource.from_dto(result),
        page=result.page,
        size=result.size,
        total=result.total,
        message="Document blocks retrieved",
    )


@router.post(
    "/{document_id}/analysis",
    response_model=Respuesta[AnalisisRegistradoResource],
    status_code=status.HTTP_201_CREATED,
)
async def registrar_analisis(
    document_id: UUID,
    cmd: RegistrarAnalisisRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: RegistrarAnalisis = Depends(caso_registrar_analisis),
) -> Respuesta[AnalisisRegistradoResource]:
    """Register the analysis result produced by the browser.

    The backend revalidates **everything** against the active template before
    persistence, and saves it in a single transaction (HU-07, 7.5).
    """
    result = await caso.execute(cmd.to_command(document_id), ctx)
    return Respuesta.ok(
        AnalisisRegistradoResource.from_dto(result),
        message="Analysis saved",
    )
