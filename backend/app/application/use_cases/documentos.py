"""Casos de uso para registrar, archivar y descargar documentos privados."""

from __future__ import annotations

import re
from dataclasses import dataclass
from uuid import UUID, uuid4

from app.application.audit.contexto import AuditContext
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.entities.documento import Documento
from app.domain.errors import (
    ConflictoError,
    DocumentoDuplicadoError,
    NoAutenticadoError,
    NoEncontradoError,
    TamanoArchivoExcedidoError,
    TipoArchivoNoAdmitidoError,
    ValidacionError,
)
from app.domain.ports.auditoria import AuditoriaRepository
from app.domain.ports.documentos import ArchivoPrivado, DocumentoRepository

PERMISO_ANALIZAR = "documentos.analizar"
PERMISO_DESCARGAR = "archivos.descargar"
URL_DESCARGA_TTL = 3600


@dataclass(frozen=True)
class RegistroDocumentoCommand:
    nombre_archivo: str
    hash_sha256: str
    total_paginas: int
    tamano_bytes: int
    tipo_mime: str


@dataclass(frozen=True)
class DocumentoRegistradoDTO:
    documento_id: UUID
    ruta: str


@dataclass(frozen=True)
class ArchivoConfirmadoDTO:
    documento_id: UUID
    ruta: str
    tamano_bytes: int
    tipo_mime: str


@dataclass(frozen=True)
class DescargaDocumentoDTO:
    url_firmada: str
    caduca_en: int


@dataclass(frozen=True)
class RegistrarDocumento:
    documentos: DocumentoRepository
    auditoria: AuditoriaRepository
    maximo_bytes: int

    async def ejecutar(
        self,
        cmd: RegistroDocumentoCommand,
        ctx: AuditContext,
    ) -> DocumentoRegistradoDTO:
        ctx.exige(PERMISO_ANALIZAR)
        if cmd.tamano_bytes > self.maximo_bytes:
            raise TamanoArchivoExcedidoError(
                f"El archivo supera el limite de {self.maximo_bytes // (1024 * 1024)} MB",
            )
        if cmd.tamano_bytes <= 0:
            raise ValidacionError("El tamano del archivo debe ser mayor que cero")
        if cmd.tipo_mime != "application/pdf":
            raise TipoArchivoNoAdmitidoError()
        if re.fullmatch(r"[0-9a-fA-F]{64}", cmd.hash_sha256) is None:
            raise ValidacionError("El hash SHA-256 debe tener 64 caracteres hexadecimales")
        if cmd.total_paginas < 1:
            raise ValidacionError("El PDF debe contener al menos una pagina")
        usuario_id = _requerir_uuid(ctx.usuario_id)
        organizacion_id = _requerir_uuid(ctx.organizacion_id)
        existente = await self.documentos.buscar_duplicado(usuario_id, cmd.hash_sha256.lower())
        if existente is not None:
            raise DocumentoDuplicadoError(str(existente))

        documento_id = uuid4()
        nombre = _sanear_nombre(cmd.nombre_archivo)
        documento = Documento(
            id=documento_id,
            usuario_id=usuario_id,
            organizacion_id=organizacion_id,
            nombre_archivo=nombre,
            hash_sha256=cmd.hash_sha256.lower(),
            total_paginas=cmd.total_paginas,
            tamano_bytes=cmd.tamano_bytes,
        )
        try:
            await self.documentos.crear(documento)
        except ConflictoError as error:
            # El indice unico es la ultima defensa ante dos registros concurrentes.
            existente = await self.documentos.buscar_duplicado(usuario_id, documento.hash_sha256)
            if existente is None:
                raise error
            raise DocumentoDuplicadoError(str(existente)) from error

        ruta = f"{documento.organizacion_id}/{documento.usuario_id}/{documento.id}.pdf"
        await self.auditoria.registrar(
            EventoAuditoria(
                actor=ctx.nombre or str(ctx.usuario_id),
                accion="documento.registrado",
                entidad="documento",
                usuario_id=ctx.usuario_id,
                organizacion_id=ctx.organizacion_id,
                entidad_id=documento_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return DocumentoRegistradoDTO(documento_id, ruta)


@dataclass(frozen=True)
class ConfirmarArchivoDocumento:
    documentos: DocumentoRepository
    archivos: ArchivoPrivado
    auditoria: AuditoriaRepository

    async def ejecutar(
        self,
        documento_id: UUID,
        ctx: AuditContext,
    ) -> ArchivoConfirmadoDTO:
        ctx.exige(PERMISO_ANALIZAR)
        usuario_id = _requerir_uuid(ctx.usuario_id)
        documento = await self.documentos.obtener(usuario_id, documento_id)
        if documento is None:
            raise NoEncontradoError("El documento no existe")
        if documento.ruta_archivo is not None:
            # Ya esta archivado: se devuelve el estado actual, sin escribir de
            # nuevo y sin repetir el evento de auditoria (CA-10: el reintento
            # no duplica nada).
            return ArchivoConfirmadoDTO(
                documento_id,
                documento.ruta_archivo,
                documento.tamano_bytes,
                documento.tipo_mime,
            )
        ruta = _ruta(documento)
        tamano_real, tipo_real = await self.archivos.metadatos(ruta)
        if tamano_real != documento.tamano_bytes:
            raise ConflictoError("El tamano del archivo no coincide con el registro")
        if tipo_real != "application/pdf":
            raise ConflictoError("El tipo MIME del archivo no es application/pdf")

        await self.documentos.confirmar_archivo(
            usuario_id,
            documento_id,
            ruta,
            tamano_real,
            tipo_real,
        )

        # La escritura se comprueba: un `PATCH` que no toca ninguna fila
        # responde 204 igual que uno que las toca, y el documento podria
        # haberse borrado mientras tanto. Sin esta comprobacion, el caso de
        # uso reportaria un archivado que no ocurrio.
        confirmado = await self.documentos.obtener(usuario_id, documento_id)
        if confirmado is None:
            raise NoEncontradoError("El documento ya no existe")
        if confirmado.ruta_archivo != ruta:
            raise ConflictoError("El archivo no pudo quedar archivado")

        await self.auditoria.registrar(
            EventoAuditoria(
                actor=ctx.nombre or str(ctx.usuario_id),
                accion="documento.archivado",
                entidad="documento",
                usuario_id=ctx.usuario_id,
                organizacion_id=ctx.organizacion_id,
                entidad_id=documento_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return ArchivoConfirmadoDTO(documento_id, ruta, tamano_real, tipo_real)


@dataclass(frozen=True)
class DescargarArchivoDocumento:
    documentos: DocumentoRepository
    archivos: ArchivoPrivado
    auditoria: AuditoriaRepository

    async def ejecutar(
        self,
        documento_id: UUID,
        ctx: AuditContext,
    ) -> DescargaDocumentoDTO:
        ctx.exige(PERMISO_DESCARGAR)
        documento = await self.documentos.obtener(
            _requerir_uuid(ctx.usuario_id),
            documento_id,
        )
        if documento is None or documento.ruta_archivo is None:
            raise NoEncontradoError("Este documento no tiene archivo archivado")
        url = await self.archivos.url_descarga(documento.ruta_archivo, URL_DESCARGA_TTL)
        await self.auditoria.registrar(
            EventoAuditoria(
                actor=ctx.nombre or str(ctx.usuario_id),
                accion="documento.descargado",
                entidad="documento",
                usuario_id=ctx.usuario_id,
                organizacion_id=ctx.organizacion_id,
                entidad_id=documento_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return DescargaDocumentoDTO(url, URL_DESCARGA_TTL)


def _requerir_uuid(valor: UUID | None) -> UUID:
    if valor is None:
        raise NoAutenticadoError()
    return valor


def _ruta(documento: Documento) -> str:
    return f"{documento.organizacion_id}/{documento.usuario_id}/{documento.id}.pdf"


def _sanear_nombre(nombre: str) -> str:
    """El nombre del cliente, como metadato: nunca como nombre de objeto.

    Se quitan los caracteres de control, los separadores de ruta y las
    secuencias `..`: un nombre de cliente puede venir con una ruta
    (`../../etc/passwd.pdf`) y eso no debe quedar en la fila (CE-01). El
    nombre del objeto lo genera el backend: `{documento_id}.pdf`.
    """
    limpio = re.sub(r"[\x00-\x1f\x7f]+", "", nombre)
    limpio = re.sub(r"[/\\]+", "", limpio)
    limpio = limpio.replace("..", "")
    limpio = limpio.strip()
    return (limpio or "documento.pdf")[:255]
