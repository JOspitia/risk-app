"""HTTP contracts for document upload, storage, and analysis."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import AliasChoices, ConfigDict, Field

from app.adapters.http.schemas.base import ApiModel
from app.adapters.http.schemas.reanalysis import ComparacionResource
from app.application.use_cases.documents import (
    AnalisisDocumentoDTO,
    AnalisisRegistradoDTO,
    ArchivoConfirmadoDTO,
    BloquesDocumentoDTO,
    DescargaDocumentoDTO,
    DocumentoDetalleDTO,
    DocumentoListadoDTO,
    DocumentoRegistradoDTO,
    PaginaDocumentosDTO,
    RegistrarAnalisisCommand,
    RegistroDocumentoCommand,
    TrabajoDTO,
    VerificarReintentoDocumentoDTO,
)


class RegistrarDocumentoRequest(ApiModel):
    """Metadata calculated by the browser; the PDF is not received here."""

    model_config = ConfigDict(extra="ignore")

    file_name: str = Field(min_length=1, max_length=1024)
    hash_sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    total_paginas: int = Field(ge=1)
    tamano_bytes: int = Field(gt=0)
    tipo_mime: str = "application/pdf"
    servicio: str = Field(alias="service", min_length=1, max_length=255)
    version_servicio: str = Field(min_length=1, max_length=100)
    assessment_name: str = Field(min_length=1, max_length=255)
    owner_defecto_nombre: str = Field(min_length=1, max_length=255)
    owner_defecto_email: str = Field(min_length=3, max_length=255)
    report_date: date | None = None
    expiration_date: date | None = None
    pentest_origen_id: UUID | None = None

    def to_command(self) -> RegistroDocumentoCommand:
        return RegistroDocumentoCommand(
            file_name=self.file_name,
            hash_sha256=self.hash_sha256,
            total_paginas=self.total_paginas,
            tamano_bytes=self.tamano_bytes,
            tipo_mime=self.tipo_mime,
            servicio=self.servicio,
            version_servicio=self.version_servicio,
            assessment_name=self.assessment_name,
            owner_defecto_nombre=self.owner_defecto_nombre,
            owner_defecto_email=self.owner_defecto_email,
            report_date=self.report_date.isoformat() if self.report_date else None,
            expiration_date=(
                self.expiration_date.isoformat() if self.expiration_date else None
            ),
            pentest_origen_id=self.pentest_origen_id,
        )


class VerificarReintentoRequest(ApiModel):
    sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    file_name: str = Field(min_length=1, max_length=1024)
    total_pages: int = Field(ge=1)
    size_bytes: int = Field(gt=0)
    mime_type: str = "application/pdf"


class EnglishApiResource(ApiModel):
    """Serialize response resources with their public English aliases."""

    model_config = ConfigDict(serialize_by_alias=True)


class VerificarReintentoResource(EnglishApiResource):
    updated: bool

    @classmethod
    def from_dto(cls, dto: VerificarReintentoDocumentoDTO) -> VerificarReintentoResource:
        return cls(updated=dto.actualizado)


class DocumentoRegistradoResource(EnglishApiResource):
    document_id: UUID
    ruta: str

    @classmethod
    def from_dto(cls, dto: DocumentoRegistradoDTO) -> DocumentoRegistradoResource:
        return cls(
            document_id=dto.document_id,
            ruta=dto.ruta,
        )


class ArchivoConfirmadoResource(EnglishApiResource):
    document_id: UUID
    ruta: str
    tamano_bytes: int
    tipo_mime: str

    @classmethod
    def from_dto(cls, dto: ArchivoConfirmadoDTO) -> ArchivoConfirmadoResource:
        return cls(
            document_id=dto.document_id,
            ruta=dto.ruta,
            tamano_bytes=dto.tamano_bytes,
            tipo_mime=dto.type_name_mime,
        )


class DescargaDocumentoResource(EnglishApiResource):
    url_firmada: str
    caduca_en: int

    @classmethod
    def from_dto(cls, dto: DescargaDocumentoDTO) -> DescargaDocumentoResource:
        return cls(url_firmada=dto.url_firmada, caduca_en=dto.caduca_en)


class EvidenciaRequest(ApiModel):
    """Location of the risk in the document.

    Sin paginas, el riesgo no es verificable: el usuario no puede
    comprobarlo sin releer el documento entero.
    """

    model_config = ConfigDict(extra="ignore")

    pages: list[int] = Field(default_factory=list)
    cita: str = ""


class RiesgoRequest(ApiModel):
    """A browser-produced risk: our wrapper and template-defined data.

    `datos` es lo que define la plantilla (PP-13); el resto es nuestro
    (`docs/ANALYSIS-RESULT-CONTRACT.md`).
    """

    model_config = ConfigDict(extra="ignore")

    key: str = ""
    titulo: str = ""
    description: str = ""
    data: dict[str, Any] = Field(default_factory=dict, alias="data")
    evidence: EvidenciaRequest = Field(default_factory=EvidenciaRequest)
    confidence: str = ""

    def a_riesgo(self) -> dict[str, Any]:
        """A risk in the form used for validation and persistence."""
        return {
            "clave": self.key,
            "titulo": self.titulo,
            "descripcion": self.description,
            "datos": self.data,
            "evidencia": {
                "paginas": list(self.evidence.pages),
                "cita": self.evidence.cita,
            },
            "confianza": self.confidence,
        }


class BloqueRequest(ApiModel):
    """A browser-produced block: its range, summary, and extracted risks.

    El navegador manda tambien `texto`: el texto del bloque. Se recibe y se
    **descarta**: el servidor no guarda texto del documento, y el texto no
    es parte del resultado (`SKILL.md` 10.5).
    """

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    indice: int = Field(
        default=0,
        validation_alias=AliasChoices("index", "chunk_index", "indice"),
    )
    start_page: int = Field(
        default=0,
        validation_alias=AliasChoices("startPage", "start_page", "paginaInicio", "pagina_inicio"),
    )
    end_page: int = Field(
        default=0,
        validation_alias=AliasChoices("endPage", "end_page", "paginaFin", "pagina_fin"),
    )
    summary: str = ""
    texto: str | None = None
    risks: list[RiesgoRequest] = Field(default_factory=list)
    datos_estructurados: list[RiesgoRequest] | None = None

    def a_bloque(self) -> dict[str, Any]:
        """Return the block in the form used for validation and persistence.

        `datos_estructurados` contains the block's risks: this is what the
        browser produces per block and what the `bloques.datos_estructurados`
        column stores.
        """
        source = self.risks if self.risks else (self.datos_estructurados or [])
        return {
            "indice": self.indice,
            "pagina_inicio": self.start_page,
            "pagina_fin": self.end_page,
            "resumen": self.summary,
            "datos_estructurados": [risk.a_riesgo() for risk in source],
        }


class RegistrarAnalisisRequest(ApiModel):
    """The result of the browser pipeline.

    The browser produces `resumen` and `riesgos` per block; the column has a
    different name (`datos_estructurados`), which `a_bloque` maps.

    The block list accepts both names used by the two clients: `bloques` (the
    `ResultadoAnalisis` form) and `resumenes` (the HTTP request form). Both
    contain the same data: index, page range, summary, and risks.

    Keys are accepted in camelCase (as produced by the browser) and snake_case
    (as used by the rest of the API).
    """

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    plantilla_id: UUID = Field(
        validation_alias=AliasChoices("template_id", "plantillaId", "plantilla_id"),
    )
    plantilla_version: int = Field(
        default=1,
        validation_alias=AliasChoices("template_version", "plantillaVersion", "plantilla_version"),
    )
    resumen_ejecutivo: str = Field(
        default="",
        validation_alias=AliasChoices("executive_summary", "resumenEjecutivo", "resumen_ejecutivo"),
    )
    risks: list[RiesgoRequest] = Field(default_factory=list)
    chunks: list[BloqueRequest] = Field(default_factory=list)
    resumenes: list[BloqueRequest] = Field(default_factory=list)
    total_bloques: int | None = None

    def to_command(self, document_id: UUID) -> RegistrarAnalisisCommand:
        """Map to the use-case command in the validated form.

        `total_bloques` is **not** used: the server counts the blocks because
        it knows how many were expected (SP-06).
        """
        chunks = self.chunks if self.chunks else self.resumenes
        return RegistrarAnalisisCommand(
            document_id=document_id,
            plantilla_id=self.plantilla_id,
            plantilla_version=self.plantilla_version,
            resumen_ejecutivo=self.resumen_ejecutivo,
            risks=[risk.a_riesgo() for risk in self.risks],
            chunks=[chunk.a_bloque() for chunk in chunks],
        )


class AnalisisRegistradoResource(EnglishApiResource):
    """Response returned after persisting the analysis.

    `comparacion` es la comparacion con el analisis anterior (CA-07): es
    `null` cuando el documento no tenia analisis previo.
    """

    document_id: UUID
    resumen_ejecutivo: str
    total_bloques: int
    comparacion: ComparacionResource | None = None

    @classmethod
    def from_dto(cls, dto: AnalisisRegistradoDTO) -> AnalisisRegistradoResource:
        return cls(
            document_id=dto.document_id,
            resumen_ejecutivo=dto.resumen_ejecutivo,
            total_bloques=dto.total_bloques,
            comparacion=(
                ComparacionResource.from_dto(dto.comparacion) if dto.comparacion else None
            ),
        )


class TrabajoResource(EnglishApiResource):
    """The document's latest job and its progress."""

    status: str
    progreso: int
    paso_actual: str | None = None
    duracion_ms: int | None = None
    error_mensaje: str | None = None

    @classmethod
    def from_dto(cls, dto: TrabajoDTO | None) -> TrabajoResource | None:
        if dto is None:
            return None
        return cls(
            status=dto.status,
            progreso=dto.progreso,
            paso_actual=dto.paso_actual,
            duracion_ms=dto.duracion_ms,
            error_mensaje=dto.error_mensaje,
        )


class DocumentoListadoResource(EnglishApiResource):
    """A document in the listing.

    `tiene_archivo` is exposed instead of `ruta_archivo`: the private bucket
    path is not exposed by the API (CA-14).
    """

    document_id: UUID
    file_name: str
    total_paginas: int
    status: str
    error_mensaje: str | None = None
    tiene_archivo: bool
    creado_en: datetime | None = None
    job: TrabajoResource | None = None
    servicio: str | None = Field(default=None, alias="service")
    version_servicio: str | None = None
    assessment_name: str | None = None
    owner_defecto_nombre: str | None = None
    owner_defecto_email: str | None = None
    report_date: date | None = None
    expiration_date: date | None = None
    pentest_origen_id: UUID | None = None

    @classmethod
    def from_dto(cls, dto: DocumentoListadoDTO) -> DocumentoListadoResource:
        return cls(
            document_id=dto.document_id,
            file_name=dto.file_name,
            total_paginas=dto.total_pages,
            status=dto.status,
            error_mensaje=dto.error_mensaje,
            tiene_archivo=dto.tiene_archivo,
            creado_en=dto.creado_en,
            job=TrabajoResource.from_dto(dto.job),
            service=dto.servicio,
            version_servicio=dto.version_servicio,
            assessment_name=dto.assessment_name,
            owner_defecto_nombre=dto.owner_defecto_nombre,
            owner_defecto_email=dto.owner_defecto_email,
            report_date=dto.report_date,
            expiration_date=dto.expiration_date,
            pentest_origen_id=dto.pentest_origen_id,
        )


class PaginaDocumentosResource(EnglishApiResource):
    """Documents on the page.

    Page metadata is carried in the envelope alongside `data` (`SKILL.md` 8):
    a client that receives only the array cannot render pagination controls
    without a second request.
    """

    documentos: list[DocumentoListadoResource] = Field(alias="documents")

    @classmethod
    def from_dto(cls, dto: PaginaDocumentosDTO) -> PaginaDocumentosResource:
        return cls(
            documents=[
                DocumentoListadoResource.from_dto(document) for document in dto.documentos
            ],
        )


class DocumentoDetalleResource(EnglishApiResource):
    """Document details, status, and progress."""

    document_id: UUID
    file_name: str
    total_paginas: int
    status: str
    error_mensaje: str | None = None
    tiene_archivo: bool
    creado_en: datetime | None = None
    job: TrabajoResource | None = None
    servicio: str | None = Field(default=None, alias="service")
    version_servicio: str | None = None
    assessment_name: str | None = None
    owner_defecto_nombre: str | None = None
    owner_defecto_email: str | None = None
    report_date: date | None = None
    expiration_date: date | None = None
    pentest_origen_id: UUID | None = None

    @classmethod
    def from_dto(cls, dto: DocumentoDetalleDTO) -> DocumentoDetalleResource:
        return cls(
            document_id=dto.document_id,
            file_name=dto.file_name,
            total_paginas=dto.total_pages,
            status=dto.status,
            error_mensaje=dto.error_mensaje,
            tiene_archivo=dto.tiene_archivo,
            creado_en=dto.creado_en,
            job=TrabajoResource.from_dto(dto.job),
            service=dto.servicio,
            version_servicio=dto.version_servicio,
            assessment_name=dto.assessment_name,
            owner_defecto_nombre=dto.owner_defecto_nombre,
            owner_defecto_email=dto.owner_defecto_email,
            report_date=dto.report_date,
            expiration_date=dto.expiration_date,
            pentest_origen_id=dto.pentest_origen_id,
        )


class ResumenBloqueResource(EnglishApiResource):
    """A block summary: its index, page range, and summary text."""

    indice: int
    pages: str
    summary: str


class EvidenciaResource(EnglishApiResource):
    """Public risk evidence, without fields outside the contract."""

    model_config = ConfigDict(extra="ignore")

    pages: list[int] = Field(default_factory=list)
    cita: str = ""


class RiesgoResource(EnglishApiResource):
    """Public risk representation; excludes all internal columns."""

    model_config = ConfigDict(extra="ignore")

    key: str = Field(alias="key")
    titulo: str = Field(alias="title")
    description: str = Field(alias="description")
    data: dict[str, Any] = Field(default_factory=dict)
    evidence: EvidenciaResource = Field(default_factory=EvidenciaResource)
    confidence: str | None = None


class AnalisisResource(EnglishApiResource):
    """Analysis data visible to the client: the security boundary.

    No sale `usuario_id`, ni `hash_sha256`, ni `ruta_archivo`, ni el
    `organizacion_id` interno (HU-09, seccion 6).
    """

    document_id: UUID
    total_bloques: int
    resumen_ejecutivo: str | None = None
    risks: list[RiesgoResource]
    resumenes: list[ResumenBloqueResource]
    plantilla_version: int | None = None

    @classmethod
    def from_dto(cls, dto: AnalisisDocumentoDTO) -> AnalisisResource:
        return cls(
            document_id=dto.document_id,
            total_bloques=dto.total_chunks,
            resumen_ejecutivo=dto.summary_ejecutivo,
            risks=[RiesgoResource.model_validate(risk) for risk in dto.risks],
            resumenes=[
                ResumenBloqueResource(
                    indice=summary.indice,
                    pages=summary.pages,
                    summary=summary.summary,
                )
                for summary in dto.summaryes
            ],
            plantilla_version=dto.plantilla_version,
        )


class BloqueResource(EnglishApiResource):
    """A document block: its range, summary, and data."""

    indice: int
    pages: str
    summary: str
    data: list[RiesgoResource]


class BloquesDocumentoResource(EnglishApiResource):
    """Blocks on the page. Metadata is included in the envelope."""

    chunks: list[BloqueResource]

    @classmethod
    def from_dto(cls, dto: BloquesDocumentoDTO) -> BloquesDocumentoResource:
        return cls(
            chunks=[
                BloqueResource(
                    indice=chunk.indice,
                    pages=chunk.pages,
                    summary=chunk.summary,
                    data=[RiesgoResource.model_validate(risk) for risk in chunk.items],
                )
                for chunk in dto.chunks
            ],
        )
