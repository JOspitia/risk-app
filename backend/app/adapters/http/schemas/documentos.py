"""Contratos HTTP de carga, archivo y analisis de documentos."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from app.application.use_cases.documentos import (
    AnalisisRegistradoDTO,
    ArchivoConfirmadoDTO,
    DescargaDocumentoDTO,
    DocumentoRegistradoDTO,
    RegistrarAnalisisCommand,
    RegistroDocumentoCommand,
)


class RegistrarDocumentoRequest(BaseModel):
    """Metadatos calculados por el navegador; no recibe el PDF."""

    model_config = ConfigDict(extra="ignore")

    nombre_archivo: str = Field(min_length=1, max_length=1024)
    hash_sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    total_paginas: int = Field(ge=1)
    tamano_bytes: int = Field(gt=0)
    tipo_mime: str = "application/pdf"

    def a_command(self) -> RegistroDocumentoCommand:
        return RegistroDocumentoCommand(
            nombre_archivo=self.nombre_archivo,
            hash_sha256=self.hash_sha256,
            total_paginas=self.total_paginas,
            tamano_bytes=self.tamano_bytes,
            tipo_mime=self.tipo_mime,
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
    """Lo que se responde tras persistir el analisis."""

    documento_id: UUID
    resumen_ejecutivo: str
    total_bloques: int

    @classmethod
    def desde_dto(cls, dto: AnalisisRegistradoDTO) -> AnalisisRegistradoResource:
        return cls(
            documento_id=dto.documento_id,
            resumen_ejecutivo=dto.resumen_ejecutivo,
            total_bloques=dto.total_bloques,
        )
