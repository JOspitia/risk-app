"""Contratos HTTP de carga, archivo y analisis de documentos."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from app.adapters.http.schemas.reanalisis import ComparacionResource
from app.application.use_cases.documentos import (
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
)


class RegistrarDocumentoRequest(BaseModel):
    """Metadatos calculados por el navegador; no recibe el PDF."""

    model_config = ConfigDict(extra="ignore")

    nombre_archivo: str = Field(min_length=1, max_length=1024)
    hash_sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    total_paginas: int = Field(ge=1)
    tamano_bytes: int = Field(gt=0)
    tipo_mime: str = "application/pdf"
    servicio: str = Field(min_length=1, max_length=255)
    version_servicio: str = Field(min_length=1, max_length=100)
    nombre_evaluacion: str = Field(min_length=1, max_length=255)
    owner_defecto_nombre: str = Field(min_length=1, max_length=255)
    owner_defecto_email: str = Field(min_length=3, max_length=255)
    fecha_reporte: date | None = None
    fecha_vencimiento: date | None = None
    pentest_origen_id: UUID | None = None

    def a_command(self) -> RegistroDocumentoCommand:
        return RegistroDocumentoCommand(
            nombre_archivo=self.nombre_archivo,
            hash_sha256=self.hash_sha256,
            total_paginas=self.total_paginas,
            tamano_bytes=self.tamano_bytes,
            tipo_mime=self.tipo_mime,
            servicio=self.servicio,
            version_servicio=self.version_servicio,
            nombre_evaluacion=self.nombre_evaluacion,
            owner_defecto_nombre=self.owner_defecto_nombre,
            owner_defecto_email=self.owner_defecto_email,
            fecha_reporte=self.fecha_reporte.isoformat() if self.fecha_reporte else None,
            fecha_vencimiento=(
                self.fecha_vencimiento.isoformat() if self.fecha_vencimiento else None
            ),
            pentest_origen_id=self.pentest_origen_id,
        )


class DocumentoRegistradoResource(BaseModel):
    documento_id: UUID
    ruta: str

    @classmethod
    def desde_dto(cls, dto: DocumentoRegistradoDTO) -> DocumentoRegistradoResource:
        return cls(
            documento_id=dto.documento_id,
            ruta=dto.ruta,
        )


class ArchivoConfirmadoResource(BaseModel):
    documento_id: UUID
    ruta: str
    tamano_bytes: int
    tipo_mime: str

    @classmethod
    def desde_dto(cls, dto: ArchivoConfirmadoDTO) -> ArchivoConfirmadoResource:
        return cls(
            documento_id=dto.documento_id,
            ruta=dto.ruta,
            tamano_bytes=dto.tamano_bytes,
            tipo_mime=dto.tipo_mime,
        )


class DescargaDocumentoResource(BaseModel):
    url_firmada: str
    caduca_en: int

    @classmethod
    def desde_dto(cls, dto: DescargaDocumentoDTO) -> DescargaDocumentoResource:
        return cls(url_firmada=dto.url_firmada, caduca_en=dto.caduca_en)


class EvidenciaRequest(BaseModel):
    """Donde esta el riesgo en el documento.

    Sin paginas, el riesgo no es verificable: el usuario no puede
    comprobarlo sin releer el documento entero.
    """

    model_config = ConfigDict(extra="ignore")

    paginas: list[int] = Field(default_factory=list)
    cita: str = ""


class RiesgoRequest(BaseModel):
    """El riesgo del navegador: nuestro envoltorio y los datos de la plantilla.

    `datos` es lo que define la plantilla (PP-13); el resto es nuestro
    (`docs/CONTRATO-RESULTADO-ANALISIS.md`).
    """

    model_config = ConfigDict(extra="ignore")

    clave: str = ""
    titulo: str = ""
    descripcion: str = ""
    datos: dict[str, Any] = Field(default_factory=dict)
    evidencia: EvidenciaRequest = Field(default_factory=EvidenciaRequest)
    confianza: str = ""

    def a_riesgo(self) -> dict[str, Any]:
        """El riesgo en la forma que se valida y se persiste."""
        return {
            "clave": self.clave,
            "titulo": self.titulo,
            "descripcion": self.descripcion,
            "datos": self.datos,
            "evidencia": {
                "paginas": list(self.evidencia.paginas),
                "cita": self.evidencia.cita,
            },
            "confianza": self.confianza,
        }


class BloqueRequest(BaseModel):
    """Un bloque del navegador: su rango, su resumen y los riesgos que produjo.

    El navegador manda tambien `texto`: el texto del bloque. Se recibe y se
    **descarta**: el servidor no guarda texto del documento, y el texto no
    es parte del resultado (`SKILL.md` 10.5).
    """

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    indice: int = 0
    pagina_inicio: int = Field(
        default=0,
        validation_alias=AliasChoices("paginaInicio", "pagina_inicio"),
    )
    pagina_fin: int = Field(
        default=0,
        validation_alias=AliasChoices("paginaFin", "pagina_fin"),
    )
    resumen: str = ""
    texto: str | None = None
    riesgos: list[RiesgoRequest] = Field(default_factory=list)
    datos_estructurados: list[RiesgoRequest] | None = None

    def a_bloque(self) -> dict[str, Any]:
        """El bloque en la forma que se valida y se persiste.

        `datos_estructurados` son los riesgos del bloque: es lo que el
        navegador produce por bloque, y es donde los guarda la columna
        `bloques.datos_estructurados`.
        """
        origen = self.riesgos if self.riesgos else (self.datos_estructurados or [])
        return {
            "indice": self.indice,
            "pagina_inicio": self.pagina_inicio,
            "pagina_fin": self.pagina_fin,
            "resumen": self.resumen,
            "datos_estructurados": [riesgo.a_riesgo() for riesgo in origen],
        }


class RegistrarAnalisisRequest(BaseModel):
    """El resultado del pipeline del navegador.

    El navegador produce `resumen` y `riesgos` por bloque; el nombre de la
    columna es otro (`datos_estructurados`), y el mapeo lo hace
    `a_bloque`.

    La lista de bloques se acepta con los dos nombres que usan las dos
    puntas: `bloques` (la forma de `ResultadoAnalisis`) y `resumenes` (la
    forma que viaja en la peticion HTTP). Las dos llevan lo mismo: indice,
    rango de paginas, resumen y riesgos.

    Las claves se aceptan en camelCase (como las produce el navegador) y en
    snake_case (como las nombra el resto de la API).
    """

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    plantilla_id: UUID = Field(
        validation_alias=AliasChoices("plantillaId", "plantilla_id"),
    )
    plantilla_version: int = Field(
        default=1,
        validation_alias=AliasChoices("plantillaVersion", "plantilla_version"),
    )
    resumen_ejecutivo: str = Field(
        default="",
        validation_alias=AliasChoices("resumenEjecutivo", "resumen_ejecutivo"),
    )
    riesgos: list[RiesgoRequest] = Field(default_factory=list)
    bloques: list[BloqueRequest] = Field(default_factory=list)
    resumenes: list[BloqueRequest] = Field(default_factory=list)
    total_bloques: int | None = None

    def a_command(self, documento_id: UUID) -> RegistrarAnalisisCommand:
        """El comando del caso de uso, con la forma que se valida.

        `total_bloques` **no** se usa: el numero de bloques lo cuenta el
        servidor, que es el que sabe cuantos esperaba (SP-06).
        """
        bloques = self.bloques if self.bloques else self.resumenes
        return RegistrarAnalisisCommand(
            documento_id=documento_id,
            plantilla_id=self.plantilla_id,
            plantilla_version=self.plantilla_version,
            resumen_ejecutivo=self.resumen_ejecutivo,
            riesgos=[riesgo.a_riesgo() for riesgo in self.riesgos],
            bloques=[bloque.a_bloque() for bloque in bloques],
        )


class AnalisisRegistradoResource(BaseModel):
    """Lo que se responde tras persistir el analisis.

    `comparacion` es la comparacion con el analisis anterior (CA-07): es
    `null` cuando el documento no tenia analisis previo.
    """

    documento_id: UUID
    resumen_ejecutivo: str
    total_bloques: int
    comparacion: ComparacionResource | None = None

    @classmethod
    def desde_dto(cls, dto: AnalisisRegistradoDTO) -> AnalisisRegistradoResource:
        return cls(
            documento_id=dto.documento_id,
            resumen_ejecutivo=dto.resumen_ejecutivo,
            total_bloques=dto.total_bloques,
            comparacion=(
                ComparacionResource.desde_dto(dto.comparacion) if dto.comparacion else None
            ),
        )


class TrabajoResource(BaseModel):
    """El ultimo trabajo del documento: su avance."""

    estado: str
    progreso: int
    paso_actual: str | None = None
    duracion_ms: int | None = None
    error_mensaje: str | None = None

    @classmethod
    def desde_dto(cls, dto: TrabajoDTO | None) -> TrabajoResource | None:
        if dto is None:
            return None
        return cls(
            estado=dto.estado,
            progreso=dto.progreso,
            paso_actual=dto.paso_actual,
            duracion_ms=dto.duracion_ms,
            error_mensaje=dto.error_mensaje,
        )


class DocumentoListadoResource(BaseModel):
    """Un documento en el listado.

    `tiene_archivo` si no `ruta_archivo`: la ruta en el bucket privado no
    sale de la API (CA-14).
    """

    documento_id: UUID
    nombre_archivo: str
    total_paginas: int
    estado: str
    error_mensaje: str | None = None
    tiene_archivo: bool
    creado_en: datetime | None = None
    trabajo: TrabajoResource | None = None
    servicio: str | None = None
    version_servicio: str | None = None
    nombre_evaluacion: str | None = None
    owner_defecto_nombre: str | None = None
    owner_defecto_email: str | None = None
    fecha_reporte: date | None = None
    fecha_vencimiento: date | None = None
    pentest_origen_id: UUID | None = None

    @classmethod
    def desde_dto(cls, dto: DocumentoListadoDTO) -> DocumentoListadoResource:
        return cls(
            documento_id=dto.documento_id,
            nombre_archivo=dto.nombre_archivo,
            total_paginas=dto.total_paginas,
            estado=dto.estado,
            error_mensaje=dto.error_mensaje,
            tiene_archivo=dto.tiene_archivo,
            creado_en=dto.creado_en,
            trabajo=TrabajoResource.desde_dto(dto.trabajo),
            servicio=dto.servicio,
            version_servicio=dto.version_servicio,
            nombre_evaluacion=dto.nombre_evaluacion,
            owner_defecto_nombre=dto.owner_defecto_nombre,
            owner_defecto_email=dto.owner_defecto_email,
            fecha_reporte=dto.fecha_reporte,
            fecha_vencimiento=dto.fecha_vencimiento,
            pentest_origen_id=dto.pentest_origen_id,
        )


class PaginaDocumentosResource(BaseModel):
    """Los documentos de la pagina.

    Los metadatos de pagina viajan en el envelope, al lado de `data`
    (`SKILL.md` 8): un cliente que recibe solo el array no puede pintar los
    controles de paginacion sin una segunda peticion.
    """

    documentos: list[DocumentoListadoResource]

    @classmethod
    def desde_dto(cls, dto: PaginaDocumentosDTO) -> PaginaDocumentosResource:
        return cls(
            documentos=[
                DocumentoListadoResource.desde_dto(documento) for documento in dto.documentos
            ],
        )


class DocumentoDetalleResource(BaseModel):
    """El detalle de un documento: su estado y su avance."""

    documento_id: UUID
    nombre_archivo: str
    total_paginas: int
    estado: str
    error_mensaje: str | None = None
    tiene_archivo: bool
    creado_en: datetime | None = None
    trabajo: TrabajoResource | None = None
    servicio: str | None = None
    version_servicio: str | None = None
    nombre_evaluacion: str | None = None
    owner_defecto_nombre: str | None = None
    owner_defecto_email: str | None = None
    fecha_reporte: date | None = None
    fecha_vencimiento: date | None = None
    pentest_origen_id: UUID | None = None

    @classmethod
    def desde_dto(cls, dto: DocumentoDetalleDTO) -> DocumentoDetalleResource:
        return cls(
            documento_id=dto.documento_id,
            nombre_archivo=dto.nombre_archivo,
            total_paginas=dto.total_paginas,
            estado=dto.estado,
            error_mensaje=dto.error_mensaje,
            tiene_archivo=dto.tiene_archivo,
            creado_en=dto.creado_en,
            trabajo=TrabajoResource.desde_dto(dto.trabajo),
            servicio=dto.servicio,
            version_servicio=dto.version_servicio,
            nombre_evaluacion=dto.nombre_evaluacion,
            owner_defecto_nombre=dto.owner_defecto_nombre,
            owner_defecto_email=dto.owner_defecto_email,
            fecha_reporte=dto.fecha_reporte,
            fecha_vencimiento=dto.fecha_vencimiento,
            pentest_origen_id=dto.pentest_origen_id,
        )


class ResumenBloqueResource(BaseModel):
    """El resumen de un bloque: su indice, su rango de paginas y su resumen."""

    indice: int
    paginas: str
    resumen: str


class EvidenciaResource(BaseModel):
    """Evidencia publica de un riesgo, sin campos ajenos al contrato."""

    model_config = ConfigDict(extra="ignore")

    paginas: list[int] = Field(default_factory=list)
    cita: str = ""


class RiesgoResource(BaseModel):
    """Forma publica de un riesgo; descarta cualquier columna interna."""

    model_config = ConfigDict(extra="ignore")

    clave: str
    titulo: str
    descripcion: str
    datos: dict[str, Any] = Field(default_factory=dict)
    evidencia: EvidenciaResource = Field(default_factory=EvidenciaResource)
    confianza: str | None = None


class AnalisisResource(BaseModel):
    """Lo que el cliente ve del analisis. La frontera de seguridad.

    No sale `usuario_id`, ni `hash_sha256`, ni `ruta_archivo`, ni el
    `organizacion_id` interno (HU-09, seccion 6).
    """

    documento_id: UUID
    total_bloques: int
    resumen_ejecutivo: str | None = None
    riesgos: list[RiesgoResource]
    resumenes: list[ResumenBloqueResource]
    plantilla_version: int | None = None

    @classmethod
    def desde_dto(cls, dto: AnalisisDocumentoDTO) -> AnalisisResource:
        return cls(
            documento_id=dto.documento_id,
            total_bloques=dto.total_bloques,
            resumen_ejecutivo=dto.resumen_ejecutivo,
            riesgos=[RiesgoResource.model_validate(riesgo) for riesgo in dto.riesgos],
            resumenes=[
                ResumenBloqueResource(
                    indice=resumen.indice,
                    paginas=resumen.paginas,
                    resumen=resumen.resumen,
                )
                for resumen in dto.resumenes
            ],
            plantilla_version=dto.plantilla_version,
        )


class BloqueResource(BaseModel):
    """Un bloque del documento: su rango, su resumen y sus datos."""

    indice: int
    paginas: str
    resumen: str
    datos: list[RiesgoResource]


class BloquesDocumentoResource(BaseModel):
    """Los bloques de la pagina. Los metadatos van en el envelope."""

    bloques: list[BloqueResource]

    @classmethod
    def desde_dto(cls, dto: BloquesDocumentoDTO) -> BloquesDocumentoResource:
        return cls(
            bloques=[
                BloqueResource(
                    indice=bloque.indice,
                    paginas=bloque.paginas,
                    resumen=bloque.resumen,
                    datos=[RiesgoResource.model_validate(riesgo) for riesgo in bloque.datos],
                )
                for bloque in dto.bloques
            ],
        )
