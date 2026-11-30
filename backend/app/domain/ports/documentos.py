"""Puertos de persistencia de documentos y almacenamiento privado."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from app.domain.entities.documento import Documento


class DocumentoRepository(Protocol):
    """Lectura y escritura de los metadatos del documento."""

    async def buscar_duplicado(self, usuario_id: UUID, hash_sha256: str) -> UUID | None: ...

    async def crear(self, documento: Documento) -> None: ...

    async def obtener(self, usuario_id: UUID, documento_id: UUID) -> Documento | None: ...

    async def obtener_visible(self, documento_id: UUID) -> Documento | None: ...

    async def listar(self, criterio: CriterioListado) -> PaginaDocumentos: ...

    async def confirmar_archivo(
        self,
        usuario_id: UUID,
        documento_id: UUID,
        ruta: str,
        tamano_bytes: int,
        tipo_mime: str,
    ) -> None: ...

    async def eliminar(
        self,
        documento_id: UUID,
        ip: str | None,
        user_agent: str | None,
    ) -> None: ...


class ArchivoPrivado(Protocol):
    """Operaciones del almacenamiento hechas con el JWT del usuario."""

    async def metadatos(self, ruta: str) -> tuple[int, str]: ...

    async def url_descarga(self, ruta: str, expira_en: int) -> str: ...

    async def eliminar(self, ruta: str) -> None: ...


@dataclass(frozen=True)
class AnalisisAPersistir:
    """El resultado del analisis, en la forma que se persiste.

    Los tres ultimos campos son los que viajan a `bloques` y a
    `analisis_documentos`: `bloques` es la lista de bloques con su rango y
    sus datos estructurados, `resumenes` es un resumen por bloque y
    `riesgos` es la lista consolidada del analisis.
    """

    documento_id: UUID
    plantilla_id: UUID
    plantilla_version: int
    modelo: str
    total_bloques: int
    resumen_ejecutivo: str
    riesgos: list[dict[str, Any]]
    resumenes: list[dict[str, Any]]
    bloques: list[dict[str, Any]]


class AnalisisRepository(Protocol):
    """La persistencia del resultado, en **una sola transaccion**.

    Documento, bloques, analisis e historial se escriben juntos: no puede
    quedar un documento sin bloques ni un analisis sin documento (CA-08).
    """

    async def guardar(self, analisis: AnalisisAPersistir) -> UUID: ...

    async def obtener(self, documento_id: UUID) -> AnalisisGuardado | None: ...


@dataclass(frozen=True)
class CriterioListado:
    """Filtros de persistencia para una pagina de documentos."""

    pagina: int
    tamano: int
    estado: str | None = None
    usuario_id: UUID | None = None
    organizacion_id: UUID | None = None
    plantilla_id: UUID | None = None


@dataclass(frozen=True)
class PaginaDocumentos:
    """Documentos de una pagina y total visible para el actor."""

    documentos: list[Documento]
    total: int


@dataclass(frozen=True)
class ResumenBloque:
    """Resumen de bloque persistido dentro del analisis."""

    indice: int
    paginas: str
    resumen: str


@dataclass(frozen=True)
class AnalisisGuardado:
    """Resultado persistido, antes de mapearlo al DTO publico."""

    documento_id: UUID
    total_bloques: int
    resumen_ejecutivo: str | None
    riesgos: list[dict[str, Any]]
    resumenes: list[ResumenBloque]
    plantilla_version: int | None


@dataclass(frozen=True)
class BloqueDocumento:
    """Datos consultables de un bloque, con paginas de origen."""

    indice: int
    paginas: str
    resumen: str
    datos: list[dict[str, Any]]


@dataclass(frozen=True)
class PaginaBloques:
    """Bloques de una pagina y el total del documento."""

    bloques: list[BloqueDocumento]
    total: int


@dataclass(frozen=True)
class TrabajoDocumento:
    """Ultimo trabajo asociado a un documento."""

    id: UUID
    estado: str
    progreso: int
    paso_actual: str | None
    duracion_ms: int | None
    error_mensaje: str | None
    iniciado_en: datetime | None
    finalizado_en: datetime | None


class TrabajoDocumentoRepository(Protocol):
    """Consulta el ultimo trabajo de un documento visible."""

    async def ultimo_trabajo(self, documento_id: UUID) -> TrabajoDocumento | None: ...


class BloqueRepository(Protocol):
    """Consulta paginada de los bloques asociados a un documento."""

    async def listar(self, documento_id: UUID, pagina: int, tamano: int) -> PaginaBloques: ...
