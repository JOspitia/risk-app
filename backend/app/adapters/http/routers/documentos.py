"""Rutas HTTP de carga directa, confirmacion, descarga y analisis."""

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
    contexto_auditoria,
    requiere_perfil,
)
from app.adapters.http.responses import Respuesta, RespuestaPaginada
from app.adapters.http.schemas.documentos import (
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
)
from app.application.audit.contexto import AuditContext
from app.application.dto.perfil import PerfilDTO
from app.application.use_cases.documentos import (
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
)

router = APIRouter(prefix="/api/v1/documentos", tags=["documentos"])


@router.delete("/{documento_id}", response_model=Respuesta[None])
async def eliminar_documento(
    documento_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: EliminarDocumento = Depends(caso_eliminar_documento),
) -> Respuesta[None]:
    await caso.ejecutar(documento_id, ctx)
    return Respuesta.ok(None, mensaje="Se elimino el documento y su archivo")


@router.post(
    "",
    response_model=Respuesta[DocumentoRegistradoResource],
    status_code=status.HTTP_201_CREATED,
)
async def registrar_documento(
    cmd: RegistrarDocumentoRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: RegistrarDocumento = Depends(caso_registrar_documento),
) -> Respuesta[DocumentoRegistradoResource]:
    resultado = await caso.ejecutar(cmd.a_command(), ctx)
    return Respuesta.ok(
        DocumentoRegistradoResource.desde_dto(resultado),
        mensaje="Documento registrado. Sube el archivo para archivarlo.",
    )


@router.post(
    "/{documento_id}/archivo",
    response_model=Respuesta[ArchivoConfirmadoResource],
)
async def confirmar_archivo(
    documento_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ConfirmarArchivoDocumento = Depends(caso_confirmar_archivo),
) -> Respuesta[ArchivoConfirmadoResource]:
    resultado = await caso.ejecutar(documento_id, ctx)
    return Respuesta.ok(
        ArchivoConfirmadoResource.desde_dto(resultado),
        mensaje="Archivo archivado correctamente",
    )


@router.get(
    "/{documento_id}/descarga",
    response_model=Respuesta[DescargaDocumentoResource],
)
async def descargar_archivo(
    documento_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: DescargarArchivoDocumento = Depends(caso_descargar_archivo),
) -> Respuesta[DescargaDocumentoResource]:
    resultado = await caso.ejecutar(documento_id, ctx)
    return Respuesta.ok(
        DescargaDocumentoResource.desde_dto(resultado),
        mensaje="Enlace de descarga generado",
    )


@router.get(
    "",
    response_model=RespuestaPaginada[PaginaDocumentosResource],
)
async def listar_documentos(
    page: int = Query(1, description="Pagina del listado. Se recorta, no se rechaza"),
    size: int = Query(20, description="Documentos por pagina. Se recorta a 100"),
    filtro_estado: str = Query(
        "todos",
        description="en_proceso | completado | error | interrumpido | todos",
    ),
    filtro_ambito: str = Query(
        "mis_documentos",
        description="mis_documentos | organizacion",
    ),
    filtro_plantilla: UUID | None = Query(None),
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarDocumentos = Depends(caso_listar_documentos),
) -> RespuestaPaginada[PaginaDocumentosResource]:
    """El listado de documentos visibles para quien pregunta.

    El ambito lo decide el permiso: pedir `organizacion` sin
    `analisis.ver_todos` devuelve la lista propia, no un error (SP-04).
    """
    resultado = await caso.ejecutar(
        FiltrosListado(
            pagina=page,
            tamano=size,
            estado=filtro_estado,
            ambito=filtro_ambito,
            plantilla_id=filtro_plantilla,
        ),
        ctx,
    )
    return RespuestaPaginada.ok_paginada(
        PaginaDocumentosResource.desde_dto(resultado),
        pagina=resultado.pagina,
        tamano=resultado.tamano,
        total=resultado.total,
        mensaje="Documentos listados",
    )


@router.get(
    "/{documento_id}",
    response_model=Respuesta[DocumentoDetalleResource],
)
async def obtener_documento(
    documento_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerDetalleDocumento = Depends(caso_obtener_documento),
) -> Respuesta[DocumentoDetalleResource]:
    """El detalle de un documento: su estado y su avance."""
    resultado = await caso.ejecutar(documento_id, ctx)
    return Respuesta.ok(
        DocumentoDetalleResource.desde_dto(resultado),
        mensaje="Documento consultado",
    )


@router.get(
    "/{documento_id}/analisis",
    response_model=Respuesta[AnalisisResource],
)
async def obtener_analisis(
    documento_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerAnalisisDocumento = Depends(caso_obtener_analisis),
) -> Respuesta[AnalisisResource]:
    """El analisis del documento, mapeado por el DTO.

    Si el documento todavia no tiene analisis, es 404: nunca un analisis
    vacio (SP-11 y SP-12).
    """
    resultado = await caso.ejecutar(documento_id, ctx)
    return Respuesta.ok(
        AnalisisResource.desde_dto(resultado),
        mensaje="Analisis consultado",
    )


@router.get(
    "/{documento_id}/bloques",
    response_model=RespuestaPaginada[BloquesDocumentoResource],
)
async def obtener_bloques(
    documento_id: UUID,
    page: int = Query(1, description="Pagina de bloques. Se recorta"),
    size: int = Query(20, description="Bloques por pagina. Se recorta a 100"),
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerBloquesDocumento = Depends(caso_obtener_bloques),
) -> RespuestaPaginada[BloquesDocumentoResource]:
    """Los bloques del documento: de que pagina salio cada dato."""
    resultado = await caso.ejecutar(documento_id, page, size, ctx)
    return RespuestaPaginada.ok_paginada(
        BloquesDocumentoResource.desde_dto(resultado),
        pagina=resultado.pagina,
        tamano=resultado.tamano,
        total=resultado.total,
        mensaje="Bloques del documento",
    )


@router.post(
    "/{documento_id}/analisis",
    response_model=Respuesta[AnalisisRegistradoResource],
    status_code=status.HTTP_201_CREATED,
)
async def registrar_analisis(
    documento_id: UUID,
    cmd: RegistrarAnalisisRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: RegistrarAnalisis = Depends(caso_registrar_analisis),
) -> Respuesta[AnalisisRegistradoResource]:
    """Registra el resultado del analisis del navegador.

    El backend revalida **todo** contra la plantilla activa antes de
    persistir, y persiste en una sola transaccion (HU-07, 7.5).
    """
    resultado = await caso.ejecutar(cmd.a_command(documento_id), ctx)
    return Respuesta.ok(
        AnalisisRegistradoResource.desde_dto(resultado),
        mensaje="Analisis registrado",
    )
