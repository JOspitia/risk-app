"""Contratos HTTP de carga y archivo de documentos."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.application.use_cases.documentos import (
    ArchivoConfirmadoDTO,
    DescargaDocumentoDTO,
    DocumentoRegistradoDTO,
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
