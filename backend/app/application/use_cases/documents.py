"""Use cases for registering, archiving, and downloading private documents."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID, uuid4

from app.application.audit.context import AuditContext
from app.application.dto.reanalysis import ComparacionAnalisisDTO, comparacion_a_dto
from app.application.use_cases.model_configuration import OVERLAP_POR_DEFECTO
from app.domain.entities.audit import AuditEvent
from app.domain.entities.document import Document
from app.domain.entities.model_engine import (
    MODELO_POR_DEFECTO,
    EngineModel,
    modelos_del_catalogo,
)
from app.domain.errors import (
    ConflictError,
    DomainError,
    DuplicateDocumentError,
    FileSizeLimitExceededError,
    ForbiddenError,
    InactiveTemplateError,
    InvalidAnalysisBlocksError,
    InvalidConfigurationError,
    NotFoundError,
    ServiceUnavailableError,
    UnauthenticatedError,
    UnexpectedError,
    UnsupportedFileTypeError,
    ValidationError,
)
from app.domain.ports.audit import AuditRepository
from app.domain.ports.documents import (
    AnalisisAPersistir,
    AnalisisRepository,
    ArchivoPrivado,
    BloqueRepository,
    CriterioListado,
    DocumentoRepository,
    TrabajoDocumentoRepository,
)
from app.domain.ports.model_configuration import ConfiguracionMotorRepository
from app.domain.ports.reanalysis import AnalisisConsulta, AnalisisVigente
from app.domain.ports.templates import PlantillaExtraccion, PlantillaRepository
from app.domain.services.analysis_comparison import ComparableAnalysis, compare_analyses
from app.domain.services.analysis_validation import validate_persisted_analysis_result
from app.domain.services.model_configuration import (
    TOKENS_POR_PAGINA,
    TOKENS_RESERVADOS,
    calcular_paginas_por_bloque,
)

PERMISO_ANALIZAR = "documents.analyze"
PERMISO_DESCARGAR = "files.download"
PERMISO_VER = "documents.view"
PERMISO_VER_TODOS = "analyses.view_all"
PERMISO_BORRAR = "documents.delete"
PERMISO_ADMINISTRAR_USUARIOS = "users.manage"
URL_DESCARGA_TTL = 3600
REINTENTOS_BORRADO = 3
TAMANO_PAGINA_POR_DEFECTO = 20
TAMANO_PAGINA_MAXIMO = 100
MAXIMO_BLOQUES_POR_CONSULTA = 100


@dataclass(frozen=True)
class RegistroDocumentoCommand:
    file_name: str
    hash_sha256: str
    total_pages: int
    tamano_bytes: int
    type_name_mime: str
    servicio: str
    version_servicio: str
    assessment_name: str
    owner_defecto_nombre: str
    owner_defecto_email: str
    report_date: str | None = None
    expiration_date: str | None = None
    pentest_origen_id: UUID | None = None

    def __init__(
        self,
        file_name: str,
        hash_sha256: str,
        total_pages: int | None = None,
        tamano_bytes: int = 0,
        type_name_mime: str | None = None,
        servicio: str = "",
        version_servicio: str = "",
        assessment_name: str = "",
        owner_defecto_nombre: str = "",
        owner_defecto_email: str = "",
        report_date: str | None = None,
        expiration_date: str | None = None,
        pentest_origen_id: UUID | None = None,
        *,
        total_paginas: int | None = None,
        tipo_mime: str | None = None,
    ) -> None:
        pages = total_pages if total_pages is not None else total_paginas
        mime = type_name_mime if type_name_mime is not None else tipo_mime
        if pages is None or mime is None:
            raise TypeError("total_pages and type_name_mime are required")
        values = locals()
        for name in (
            "nombre_archivo",
            "hash_sha256",
            "tamano_bytes",
            "servicio",
            "version_servicio",
            "nombre_evaluacion",
            "owner_defecto_nombre",
            "owner_defecto_email",
            "fecha_reporte",
            "fecha_vencimiento",
            "pentest_origen_id",
        ):
            object.__setattr__(self, name, values[name])
        object.__setattr__(self, "total_pages", pages)
        object.__setattr__(self, "type_name_mime", mime)


@dataclass(frozen=True)
class DocumentoRegistradoDTO:
    document_id: UUID
    ruta: str


@dataclass(frozen=True)
class VerificarReintentoDocumentoDTO:
    actualizado: bool


@dataclass(frozen=True)
class VerificarReintentoDocumento:
    """Update metadata for a replacement PDF on an unarchived document."""

    documents: DocumentoRepository
    maximum_bytes: int = 50 * 1024 * 1024

    async def execute(
        self,
        document_id: UUID,
        file_name: str,
        hash_sha256: str,
        total_paginas: int,
        tamano_bytes: int,
        tipo_mime: str,
        ctx: AuditContext,
    ) -> VerificarReintentoDocumentoDTO:
        ctx.require(PERMISO_ANALIZAR)
        if re.fullmatch(r"[0-9a-fA-F]{64}", hash_sha256) is None:
            raise ValidationError("The SHA-256 hash must contain 64 hexadecimal characters")
        if total_paginas < 1:
            raise ValidationError("A PDF must contain at least one page")
        if tamano_bytes < 1 or tamano_bytes > self.maximum_bytes:
            raise FileSizeLimitExceededError()
        if tipo_mime != "application/pdf":
            raise UnsupportedFileTypeError("Only PDF files are supported")
        user_id = _requerir_uuid(ctx.user_id)
        document = await self.documents.get(user_id, document_id)
        if document is None:
            raise NotFoundError("The document does not exist")
        if document.storage_path is not None:
            raise ConflictError("The document already has an archived PDF")
        if await self.documents.has_analysis(document_id):
            raise ConflictError("A document with an analysis cannot replace its PDF")
        duplicate_id = await self.documents.find_duplicate(user_id, hash_sha256.lower())
        if duplicate_id is not None and duplicate_id != document_id:
            raise DuplicateDocumentError(str(duplicate_id))
        await self.documents.update_pending_metadata(
            user_id,
            document_id,
            _sanear_nombre(file_name),
            hash_sha256.lower(),
            total_paginas,
            tamano_bytes,
            tipo_mime,
        )
        return VerificarReintentoDocumentoDTO(actualizado=True)


@dataclass(frozen=True)
class ArchivoConfirmadoDTO:
    document_id: UUID
    ruta: str
    tamano_bytes: int
    type_name_mime: str


@dataclass(frozen=True)
class DescargaDocumentoDTO:
    url_firmada: str
    caduca_en: int


@dataclass(frozen=True)
class RegistrarDocumento:
    documents: DocumentoRepository
    audit: AuditRepository
    maximum_bytes: int

    def __init__(
        self,
        documents: DocumentoRepository,
        audit: AuditRepository,
        maximum_bytes: int,
    ) -> None:
        object.__setattr__(self, "documents", documents)
        object.__setattr__(self, "audit", audit)
        object.__setattr__(self, "maximum_bytes", maximum_bytes)

    async def execute(
        self,
        cmd: RegistroDocumentoCommand,
        ctx: AuditContext,
    ) -> DocumentoRegistradoDTO:
        ctx.require(PERMISO_ANALIZAR)
        if cmd.tamano_bytes > self.maximum_bytes:
            raise FileSizeLimitExceededError(
                f"The file exceeds the {self.maximum_bytes // (1024 * 1024)} MB limit",
            )
        if cmd.tamano_bytes <= 0:
            raise ValidationError("File size must be greater than zero")
        if cmd.type_name_mime != "application/pdf":
            raise UnsupportedFileTypeError()
        if re.fullmatch(r"[0-9a-fA-F]{64}", cmd.hash_sha256) is None:
            raise ValidationError("The SHA-256 hash must contain 64 hexadecimal characters")
        if cmd.total_pages < 1:
            raise ValidationError("The PDF must contain at least one page")
        campos = {
            "Service": cmd.servicio,
            "Service version": cmd.version_servicio,
            "Report name": cmd.assessment_name,
            "Owner name": cmd.owner_defecto_nombre,
            "Owner email": cmd.owner_defecto_email,
        }
        for etiqueta, value in campos.items():
            if not value.strip():
                raise ValidationError(f"{etiqueta} is required")
            if len(value.strip()) > 255:
                raise ValidationError(f"{etiqueta} cannot exceed 255 characters")
        if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", cmd.owner_defecto_email.strip()) is None:
            raise ValidationError("Owner email must be a valid email address")
        for etiqueta, fecha_texto in (
            ("Report date", cmd.report_date),
            ("Expiration date", cmd.expiration_date),
        ):
            if fecha_texto is not None:
                try:
                    date.fromisoformat(fecha_texto)
                except ValueError as error:
                    raise ValidationError(f"{etiqueta} must use YYYY-MM-DD format") from error
        user_id = _requerir_uuid(ctx.user_id)
        organization_id = _requerir_uuid(ctx.organization_id)
        existente = await self.documents.find_duplicate(user_id, cmd.hash_sha256.lower())
        if existente is not None:
            raise DuplicateDocumentError(str(existente))

        document_id = uuid4()
        name = _sanear_nombre(cmd.file_name)
        document = Document(
            id=document_id,
            user_id=user_id,
            organization_id=organization_id,
            file_name=name,
            hash_sha256=cmd.hash_sha256.lower(),
            total_pages=cmd.total_pages,
            mime_type=cmd.type_name_mime,
            size_bytes=cmd.tamano_bytes,
            service=cmd.servicio.strip(),
            service_version=cmd.version_servicio.strip(),
            assessment_name=cmd.assessment_name.strip(),
            default_owner_name=cmd.owner_defecto_nombre.strip(),
            default_owner_email=cmd.owner_defecto_email.strip().lower(),
            report_date=date.fromisoformat(cmd.report_date) if cmd.report_date else None,
            expiration_date=(
                date.fromisoformat(cmd.expiration_date) if cmd.expiration_date else None
            ),
            source_pentest_id=cmd.pentest_origen_id,
        )
        try:
            await self.documents.create(document)
        except ConflictError as error:
            # The unique indice is the final safeguard against concurrent records.
            existente = await self.documents.find_duplicate(user_id, document.hash_sha256)
            if existente is None:
                raise error
            raise DuplicateDocumentError(str(existente)) from error

        ruta = f"{document.organization_id}/{document.user_id}/{document.id}.pdf"
        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action="documento.registrado",
                entity="documento",
                user_id=ctx.user_id,
                organization_id=ctx.organization_id,
                entidad_id=document_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return DocumentoRegistradoDTO(document_id, ruta)


@dataclass(frozen=True)
class ConfirmarArchivoDocumento:
    documents: DocumentoRepository
    archivos: ArchivoPrivado
    audit: AuditRepository

    async def execute(
        self,
        document_id: UUID,
        ctx: AuditContext,
    ) -> ArchivoConfirmadoDTO:
        ctx.require(PERMISO_ANALIZAR)
        user_id = _requerir_uuid(ctx.user_id)
        document = await self.documents.get(user_id, document_id)
        if document is None:
            raise NotFoundError("The document does not exist")
        if document.storage_path is not None:
            # Already archived: return the current state without writing again
            # or duplicating the audit event (CA-10: retries do not duplicate data).
            return ArchivoConfirmadoDTO(
                document_id,
                document.storage_path,
                document.size_bytes,
                document.mime_type,
            )
        ruta = _path(document)
        tamano_real, type_name_real = await self.archivos.metadata(ruta)
        if tamano_real != document.size_bytes:
            raise ConflictError("The file size does not match the record")
        if type_name_real != "application/pdf":
            raise ConflictError("The file MIME type is not application/pdf")

        await self.documents.confirm_file(
            user_id,
            document_id,
            ruta,
            tamano_real,
            type_name_real,
        )

        # Verify the write: a `PATCH` that affects no rows still returns 204,
        # and the document may have been deleted in the meantime. Without this
        # check, the use case would report an archival that never happened.
        confirmado = await self.documents.get(user_id, document_id)
        if confirmado is None:
            raise NotFoundError("The document no longer exists")
        if confirmado.storage_path != ruta:
            raise ConflictError("The file could not be archived")

        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action="documento.archivado",
                entity="documento",
                user_id=ctx.user_id,
                organization_id=ctx.organization_id,
                entidad_id=document_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return ArchivoConfirmadoDTO(document_id, ruta, tamano_real, type_name_real)


@dataclass(frozen=True)
class DescargarArchivoDocumento:
    documents: DocumentoRepository
    archivos: ArchivoPrivado
    audit: AuditRepository

    async def execute(
        self,
        document_id: UUID,
        ctx: AuditContext,
    ) -> DescargaDocumentoDTO:
        ctx.require(PERMISO_DESCARGAR)
        document = await self.documents.get(
            _requerir_uuid(ctx.user_id),
            document_id,
        )
        if document is None or document.storage_path is None:
            raise NotFoundError("This document has no archived file")
        url = await self.archivos.download_url(document.storage_path, URL_DESCARGA_TTL)
        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action="documento.descargado",
                entity="documento",
                user_id=ctx.user_id,
                organization_id=ctx.organization_id,
                entidad_id=document_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return DescargaDocumentoDTO(url, URL_DESCARGA_TTL)


@dataclass(frozen=True)
class EliminarDocumento:
    """Delete the file and then the items that depend on the document."""

    documents: DocumentoRepository
    archivos: ArchivoPrivado
    audit: AuditRepository

    async def execute(self, document_id: UUID, ctx: AuditContext) -> None:
        ctx.require(PERMISO_BORRAR)
        user_id = _requerir_uuid(ctx.user_id)
        document = await self.documents.get_visible(document_id)
        if document is None:
            raise NotFoundError("The document does not exist")

        # Analysts also receive `documents.delete`, but only the owner may
        # delete under that role. `users.manage` identifies an administrator;
        # it must not be inferred from the delete permission.
        if document.user_id != user_id and not ctx.permissions.allows(
            PERMISO_ADMINISTRAR_USUARIOS
        ):
            raise ForbiddenError("Only the owner or an administrator can delete this document")

        if document.storage_path is not None:
            try:
                await _eliminar_archivo_verificado(self.archivos, document.storage_path)
            except DomainError as error:
                message = getattr(error, "detail", None) or str(error)
                await self._registrar_fallo(ctx, document_id, message)
                raise UnexpectedError(
                    "Could not delete the document and its file",
                    detail=message,
                ) from error

        try:
            await self.documents.delete(document_id, ctx.ip, ctx.user_agent)
        except DomainError as error:
            await self._registrar_fallo(
                ctx,
                document_id,
                getattr(error, "detail", None) or str(error),
            )
            raise

    async def _registrar_fallo(
        self,
        ctx: AuditContext,
        document_id: UUID,
        motivo: str,
    ) -> None:
        """Record the failed attempt without storing the private file path."""
        try:
            await self.audit.record(
                AuditEvent(
                    actor=ctx.name or str(ctx.user_id),
                    action="document.delete_failed",
                    entity="documento",
                    user_id=ctx.user_id,
                    organization_id=ctx.organization_id,
                    entidad_id=document_id,
                    details={"reason": motivo},
                    ip=ctx.ip,
                    user_agent=ctx.user_agent,
                ),
            )
        except Exception:
            # Do not hide the primary failure if the audit-log write also fails.
            return


async def _eliminar_archivo_verificado(archivos: ArchivoPrivado, ruta: str) -> None:
    """Retry transient failures and confirm that Storage no longer has the object."""
    for intento in range(REINTENTOS_BORRADO):
        try:
            await archivos.delete(ruta)
            break
        except NotFoundError:
            return
        except ServiceUnavailableError as error:
            if intento == REINTENTOS_BORRADO - 1:
                raise UnexpectedError(
                    "Could not delete the file from storage",
                    detail=str(error),
                ) from error
        except DomainError as error:
            raise UnexpectedError(
                "Could not delete the file from storage",
                detail=str(error),
            ) from error
    try:
        await archivos.metadata(ruta)
    except NotFoundError:
        return
    except DomainError as error:
        raise UnexpectedError(
            "Could not verify file deletion",
            detail=str(error),
        ) from error
    raise UnexpectedError("Storage reports that the file still exists")


@dataclass(frozen=True)
class RegistrarAnalisisCommand:
    """The browser result in the form used for persistence.

    `bloques` is a list of blocks with their `indice`, page range, `resumen`,
    and `items_estructurados` (the block's risks). The input adapter maps the
    names; it is the only layer that knows the browser JSON format.
    """

    document_id: UUID
    plantilla_id: UUID
    plantilla_version: int
    summary_ejecutivo: str
    risks: list[dict[str, Any]]
    chunks: list[dict[str, Any]]

    def __init__(
        self,
        document_id: UUID,
        plantilla_id: UUID,
        plantilla_version: int,
        summary_ejecutivo: str | None = None,
        risks: list[dict[str, Any]] | None = None,
        chunks: list[dict[str, Any]] | None = None,
        *,
        resumen_ejecutivo: str | None = None,
    ) -> None:
        summary = summary_ejecutivo if summary_ejecutivo is not None else resumen_ejecutivo
        if summary is None or risks is None or chunks is None:
            raise TypeError("summary_ejecutivo, riesgos, and bloques are required")
        for name, value in (
            ("documento_id", document_id),
            ("plantilla_id", plantilla_id),
            ("plantilla_version", plantilla_version),
            ("summary_ejecutivo", summary),
            ("riesgos", risks),
            ("bloques", chunks),
        ):
            object.__setattr__(self, name, value)

    @property
    def resumen_ejecutivo(self) -> str:
        return self.summary_ejecutivo


@dataclass(frozen=True)
class AnalisisRegistradoDTO:
    """Response returned after persisting the analysis.

    `comparacion` compares this result with the previous analysis (CA-07). It
    is `None` when the document had no previous analysis. It is **informational**:
    it does not block or roll back the operation.
    """

    document_id: UUID
    summary_ejecutivo: str
    total_chunks: int
    comparacion: ComparacionAnalisisDTO | None = None

    @property
    def resumen_ejecutivo(self) -> str:
        return self.summary_ejecutivo

    @property
    def total_bloques(self) -> int:
        return self.total_chunks


@dataclass(frozen=True)
class RegistrarAnalisis:
    """Register and persist the analysis result.

    **El cliente no es una frontera de confianza** (CA-05): aqui se revalida
    todo lo que el navegador ya valido, y si algo no cumple, se rechaza el
    conjunto entero y **no** se persiste nada (CA-04).

    El orden es fijo:

    1. el permiso (`documentos.analizar`), antes de leer nada (ADR-30),
    2. el documento, que tiene que ser del actor,
    3. la plantilla elegida: tiene que ser visible para la organizacion
       (o del sistema) y el resultado debe cumplir su esquema,
    4. la configuracion efectiva, que dice cuantos bloques se esperan y con
       que solapamiento (ADR-08),
    5. la validacion completa,
    6. la persistencia, en una sola transaccion (CA-08).
    """

    documents: DocumentoRepository
    templates: PlantillaRepository
    configuration: ConfiguracionMotorRepository
    analysis: AnalisisRepository
    consulta: AnalisisConsulta
    audit: AuditRepository
    modelos_disponibles: tuple[str, ...] | None = None

    async def execute(
        self,
        cmd: RegistrarAnalisisCommand,
        ctx: AuditContext,
    ) -> AnalisisRegistradoDTO:
        ctx.require(PERMISO_ANALIZAR)
        user_id = _requerir_uuid(ctx.user_id)
        organization_id = _requerir_uuid(ctx.organization_id)

        document = await self.documents.get(user_id, cmd.document_id)
        if document is None:
            raise NotFoundError("The document does not exist")
        if document.storage_path is None:
            raise ConflictError("Archive the PDF before registering its analysis")
        if document.total_pages < 1:
            raise InvalidAnalysisBlocksError("$document: the document has no paginas to analyze")

        # Only an active, visible version is allowed. Organization templates
        # take precedence; the system template is offered only when the
        # organization has no templates of its own.
        visibles = await self.templates.listar_visibles()
        propias = [row for row in visibles if row.organization_id == organization_id]
        candidatas = propias or [row for row in visibles if row.organization_id is None]
        template = next(
            (
                row
                for row in candidatas
                if row.id == cmd.plantilla_id and row.version == cmd.plantilla_version
            ),
            None,
        )
        if template is None or not template.active:
            raise InactiveTemplateError(
                "The selected template does not exist, is inactive, or is not visible"
            )

        # Chunking and model settings come from the effective configuration.
        paginas_por_bloque, overlap, modelo = await self._configuracion(
            user_id,
            organization_id,
        )

        # Revalidate EVERYTHING before persisting (CA-04, CA-05, SP-06 through SP-13).
        validate_persisted_analysis_result(
            template_schema=template.esquema,
            total_pages=document.total_pages,
            pages_per_chunk=paginas_por_bloque,
            overlap=overlap,
            chunks=cmd.chunks,
            risks=cmd.risks,
        )

        # One transaction for the document, bloques, analysis, and history
        # (CA-08). The document becomes `completed` inside it, so it is marked
        # complete only if the analysis was persisted successfully.
        #
        # Read the previous current analysis **before** saving: it will no
        # longer be current afterward, and is the "previous" comparison (CA-07).
        previous = await self.consulta.get_current_analysis(document.id)

        await self.analysis.save(
            AnalisisAPersistir(
                document_id=document.id,
                plantilla_id=template.id,
                plantilla_version=template.version,
                modelo=modelo,
                total_bloques=len(cmd.chunks),
                resumen_ejecutivo=cmd.summary_ejecutivo,
                risks=cmd.risks,
                resumenes=_summaryes(cmd.chunks),
                chunks=cmd.chunks,
            )
        )

        comparacion = _comparacion(previous, document.id, template, cmd.risks)

        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action="documento.analizado",
                entity="documento",
                user_id=ctx.user_id,
                organization_id=ctx.organization_id,
                entidad_id=document.id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return AnalisisRegistradoDTO(
            document_id=document.id,
            summary_ejecutivo=cmd.summary_ejecutivo,
            total_chunks=len(cmd.chunks),
            comparacion=comparacion,
        )

    async def _configuracion(
        self,
        user_id: UUID,
        organization_id: UUID,
    ) -> tuple[int, int, str]:
        """Return chunking parameters and the model from effective configuration.

        Precedence follows HU-04: `usuario > organizacion > default`. This
        logic is repeated here rather than calling the configuration use case,
        because that use case requires `configuracion.ver`, which is not needed
        to register an analysis. An analyst does not need permission to change
        engine configuration.
        """
        row = await self.configuration.obtener_por_usuario(user_id)
        if row is None:
            row = await self.configuration.obtener_por_organizacion(organization_id)
        if row is not None:
            return row.tamano_chunk_paginas, row.overlap_paginas, row.modelo

        modelo = self._modelo_por_defecto()
        return (
            calcular_paginas_por_bloque(
                modelo.ventana_contexto,
                TOKENS_RESERVADOS,
                TOKENS_POR_PAGINA,
            ),
            OVERLAP_POR_DEFECTO,
            modelo.key,
        )

    def _modelo_por_defecto(self) -> EngineModel:
        """Return the system default model using the same rule as HU-04."""
        catalogo = modelos_del_catalogo(self.modelos_disponibles)
        for modelo in catalogo:
            if modelo.key == MODELO_POR_DEFECTO:
                return modelo
        if catalogo:
            return catalogo[0]
        raise InvalidConfigurationError("The model catalog is empty: there is no model to use")


def _comparacion(
    previous: AnalisisVigente | None,
    document_id: UUID,
    template: PlantillaExtraccion,
    risks: list[dict[str, Any]],
) -> ComparacionAnalisisDTO | None:
    """Compare the previous analysis with the new one (CA-07).

    There is no comparison without a previous analysis: this is the
    document's first analysis, so there is nothing to compare against. The
    comparison is **informational**: it reports fewer detected fields but
    does not block or roll back the new result.
    """
    if previous is None:
        return None
    return comparacion_a_dto(
        compare_analyses(
            ComparableAnalysis(
                document_id=previous.document_id,
                plantilla_id=previous.plantilla_id,
                plantilla_version=previous.plantilla_version,
                risks=previous.risks,
            ),
            ComparableAnalysis(
                document_id=document_id,
                plantilla_id=template.id,
                plantilla_version=template.version,
                risks=risks,
            ),
        ),
    )


def _summaryes(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return a per-block summary with `indice`, `paginas`, `resumen`, and `items`.

    `paginas` is a textual range (`"1-3"`), as required by the artifact
    format (`SKILL.md` 10.5). `items` contains the block's structured items:
    the risks it produced.
    """
    return [
        {
            "indice": chunk["indice"],
            "paginas": f"{chunk['pagina_inicio']}-{chunk['pagina_fin']}",
            "resumen": chunk["resumen"],
            "items": chunk.get("items_estructurados", chunk.get("datos_estructurados", [])),
        }
        for chunk in chunks
    ]


def _requerir_uuid(value: UUID | None) -> UUID:
    if value is None:
        raise UnauthenticatedError()
    return value


# ---------------------------------------------------------------------------
# HU-09: querying results.
#
# The **DTO** is the security boundary: output must not include `user_id`,
# `sha256_hash`, `file_path` (the private-bucket ruta), or the internal
# `organization_id`.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FiltrosListado:
    """Listing filters as received from the URL."""

    page: int = 1
    size: int = TAMANO_PAGINA_POR_DEFECTO
    status: str = "todos"
    scope: str = "mis_documentos"
    plantilla_id: UUID | None = None


@dataclass(frozen=True)
class DocumentoListadoDTO:
    """A document in the listing."""

    document_id: UUID
    file_name: str
    total_pages: int
    status: str
    error_mensaje: str | None
    tiene_archivo: bool
    creado_en: datetime | None
    job: TrabajoDTO | None = None
    servicio: str | None = None
    version_servicio: str | None = None
    assessment_name: str | None = None
    owner_defecto_nombre: str | None = None
    owner_defecto_email: str | None = None
    report_date: date | None = None
    expiration_date: date | None = None
    pentest_origen_id: UUID | None = None


@dataclass(frozen=True)
class TrabajoDTO:
    """The document's latest job and its progress."""

    status: str
    progreso: int
    paso_actual: str | None
    duracion_ms: int | None
    error_mensaje: str | None


@dataclass(frozen=True)
class PaginaDocumentosDTO:
    """A page of documents and the metadata required by the UI."""

    documentos: list[DocumentoListadoDTO]
    page: int
    size: int
    total: int

    @property
    def total_pages(self) -> int:
        if self.size <= 0:
            return 0
        return -(-self.total // self.size)

    @property
    def hay_siguiente(self) -> bool:
        return self.page < self.total_pages

    @property
    def hay_anterior(self) -> bool:
        return self.page > 1


@dataclass(frozen=True)
class DocumentoDetalleDTO:
    """Document details, status, and progress."""

    document_id: UUID
    file_name: str
    total_pages: int
    status: str
    error_mensaje: str | None
    tiene_archivo: bool
    creado_en: datetime | None
    job: TrabajoDTO | None = None
    servicio: str | None = None
    version_servicio: str | None = None
    assessment_name: str | None = None
    owner_defecto_nombre: str | None = None
    owner_defecto_email: str | None = None
    report_date: date | None = None
    expiration_date: date | None = None
    pentest_origen_id: UUID | None = None


@dataclass(frozen=True)
class ResumenBloqueDTO:
    """A block summary: its index, page range, and summary text."""

    indice: int
    pages: str
    summary: str


@dataclass(frozen=True)
class AnalisisDocumentoDTO:
    """A document analysis in the API response format."""

    document_id: UUID
    total_chunks: int
    summary_ejecutivo: str | None
    risks: list[dict[str, Any]]
    summaryes: list[ResumenBloqueDTO]
    plantilla_version: int | None


@dataclass(frozen=True)
class BloqueDocumentoDTO:
    """A document block: its range, summary, and items."""

    indice: int
    pages: str
    summary: str
    items: list[dict[str, Any]]


@dataclass(frozen=True)
class BloquesDocumentoDTO:
    """A page of blocks and its metadata."""

    chunks: list[BloqueDocumentoDTO]
    page: int
    size: int
    total: int

    @property
    def total_pages(self) -> int:
        if self.size <= 0:
            return 0
        return -(-self.total // self.size)

    @property
    def hay_siguiente(self) -> bool:
        return self.page < self.total_pages

    @property
    def hay_anterior(self) -> bool:
        return self.page > 1


@dataclass(frozen=True)
class ListarDocumentos:
    """List documents visible to the requester."""

    documents: DocumentoRepository
    jobs: TrabajoDocumentoRepository

    async def execute(
        self,
        filtros: FiltrosListado,
        ctx: AuditContext,
    ) -> PaginaDocumentosDTO:
        ctx.require(PERMISO_VER)
        user_id = _requerir_uuid(ctx.user_id)
        organization_id = _requerir_uuid(ctx.organization_id)
        page = max(1, filtros.page)
        size = min(max(1, filtros.size), TAMANO_PAGINA_MAXIMO)

        # The permission determines the scope: without `analyses.view_all`, an
        # organization request returns **the user's own list**, not an error (SP-04).
        ambito_organizacion = filtros.scope == "organizacion" and ctx.permissions.allows(
            PERMISO_VER_TODOS
        )
        criterio = CriterioListado(
            page=page,
            size=size,
            status=None if filtros.status == "todos" else filtros.status,
            user_id=None if ambito_organizacion else user_id,
            organization_id=organization_id if ambito_organizacion else None,
            plantilla_id=filtros.plantilla_id,
        )
        result = await self.documents.list_page(criterio)

        documentos: list[DocumentoListadoDTO] = []
        for document in result.documentos:
            job = None
            if document.status == "en_proceso":
                ultimo = await self.jobs.get_latest_job(document.id)
                if ultimo is not None:
                    job = TrabajoDTO(
                        status=ultimo.status,
                        progreso=ultimo.progreso,
                        paso_actual=ultimo.paso_actual,
                        duracion_ms=ultimo.duracion_ms,
                        error_mensaje=ultimo.error_mensaje,
                    )
            documentos.append(
                DocumentoListadoDTO(
                    document_id=document.id,
                    file_name=document.file_name,
                    total_pages=document.total_pages,
                    status=document.status,
                    error_mensaje=document.error_message,
                    tiene_archivo=document.storage_path is not None,
                    creado_en=document.created_at,
                    job=job,
                    servicio=document.service,
                    version_servicio=document.service_version,
                    assessment_name=document.assessment_name,
                    owner_defecto_nombre=document.default_owner_name,
                    owner_defecto_email=document.default_owner_email,
                    report_date=document.report_date,
                    expiration_date=document.expiration_date,
                    pentest_origen_id=document.source_pentest_id,
                )
            )
        return PaginaDocumentosDTO(
            documentos=documentos,
            page=page,
            size=size,
            total=result.total,
        )


@dataclass(frozen=True)
class ObtenerDetalleDocumento:
    """Return document details."""

    documents: DocumentoRepository
    jobs: TrabajoDocumentoRepository

    async def execute(
        self,
        document_id: UUID,
        ctx: AuditContext,
    ) -> DocumentoDetalleDTO:
        ctx.require(PERMISO_VER)
        document = await self.documents.get_visible(document_id)
        if document is None:
            # Return 404 for documents in another organization too: the response
            # must not confirm whether that identifier exists (SP-02).
            raise NotFoundError("The document does not exist")
        ultimo = await self.jobs.get_latest_job(document_id)
        job = (
            TrabajoDTO(
                status=ultimo.status,
                progreso=ultimo.progreso,
                paso_actual=ultimo.paso_actual,
                duracion_ms=ultimo.duracion_ms,
                error_mensaje=ultimo.error_mensaje,
            )
            if ultimo is not None
            else None
        )
        return DocumentoDetalleDTO(
            document_id=document.id,
            file_name=document.file_name,
            total_pages=document.total_pages,
            status=document.status,
            error_mensaje=document.error_message,
            tiene_archivo=document.storage_path is not None,
            creado_en=document.created_at,
            job=job,
            servicio=document.service,
            version_servicio=document.service_version,
            assessment_name=document.assessment_name,
            owner_defecto_nombre=document.default_owner_name,
            owner_defecto_email=document.default_owner_email,
            report_date=document.report_date,
            expiration_date=document.expiration_date,
            pentest_origen_id=document.source_pentest_id,
        )


@dataclass(frozen=True)
class ObtenerAnalisisDocumento:
    """Return a document's persisted analysis."""

    documents: DocumentoRepository
    analysis: AnalisisRepository

    async def execute(
        self,
        document_id: UUID,
        ctx: AuditContext,
    ) -> AnalisisDocumentoDTO:
        ctx.require(PERMISO_VER)
        document = await self.documents.get_visible(document_id)
        if document is None:
            raise NotFoundError("The document does not exist")
        guardado = await self.analysis.get(document_id)
        if guardado is None:
            # The document has no analysis yet: return 404, never an empty
            # analysis (SP-11 and SP-12).
            raise NotFoundError("The document has no analysis yet")
        return AnalisisDocumentoDTO(
            document_id=guardado.document_id,
            total_chunks=guardado.total_bloques,
            summary_ejecutivo=guardado.resumen_ejecutivo,
            risks=guardado.risks,
            summaryes=[
                ResumenBloqueDTO(
                    indice=summary.indice,
                    pages=summary.pages,
                    summary=summary.summary,
                )
                for summary in guardado.resumenes
            ],
            plantilla_version=guardado.plantilla_version,
        )


@dataclass(frozen=True)
class ObtenerBloquesDocumento:
    """Return document blocks and the page each item came from (CA-09)."""

    documents: DocumentoRepository
    chunks: BloqueRepository

    async def execute(
        self,
        document_id: UUID,
        page: int,
        size: int,
        ctx: AuditContext,
    ) -> BloquesDocumentoDTO:
        ctx.require(PERMISO_VER)
        document = await self.documents.get_visible(document_id)
        if document is None:
            raise NotFoundError("The document does not exist")
        pagina_ajustada = max(1, page)
        tamano_ajustado = min(max(1, size), MAXIMO_BLOQUES_POR_CONSULTA)
        result = await self.chunks.list_page(
            document_id,
            pagina_ajustada,
            tamano_ajustado,
        )
        return BloquesDocumentoDTO(
            chunks=[
                BloqueDocumentoDTO(
                    indice=chunk.indice,
                    pages=chunk.pages,
                    summary=chunk.summary,
                    items=chunk.data,
                )
                for chunk in result.chunks
            ],
            page=pagina_ajustada,
            size=tamano_ajustado,
            total=result.total,
        )


def _path(document: Document) -> str:
    return f"{document.organization_id}/{document.user_id}/{document.id}.pdf"


def _sanear_nombre(name: str) -> str:
    """Treat the client-provided name as metadata, never as an object name.

    Remove control characters, path separators, and `..` sequences: a
    client-provided name may contain a path (`../../etc/passwd.pdf`), which
    must not be stored in the row (CE-01). The backend generates the object
    name: `{documento_id}.pdf`.
    """
    limpio = re.sub(r"[\x00-\x1f\x7f]+", "", name)
    limpio = re.sub(r"[/\\]+", "", limpio)
    limpio = limpio.replace("..", "")
    limpio = limpio.strip()
    return (limpio or "documento.pdf")[:255]
