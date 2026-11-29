"""Rutas HTTP de carga directa, confirmacion y descarga de archivos."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.adapters.http.deps import (
    caso_confirmar_archivo,
    caso_descargar_archivo,
    caso_registrar_documento,
    contexto_auditoria,
    requiere_perfil,
)
from app.adapters.http.responses import Respuesta
from app.adapters.http.schemas.documentos import (
    ArchivoConfirmadoResource,
    DescargaDocumentoResource,
    DocumentoRegistradoResource,
    RegistrarDocumentoRequest,
)
from app.application.audit.contexto import AuditContext
from app.application.dto.perfil import PerfilDTO
from app.application.use_cases.documentos import (
    ConfirmarArchivoDocumento,
    DescargarArchivoDocumento,
    RegistrarDocumento,
)

router = APIRouter(prefix="/api/v1/documentos", tags=["documentos"])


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
