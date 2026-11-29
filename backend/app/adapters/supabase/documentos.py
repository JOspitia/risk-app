"""Repositorio de documentos sobre PostgREST y el JWT del actor."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.adapters.supabase.cliente import ClienteDatos
from app.domain.entities.documento import Documento
from app.domain.errors import NoEncontradoError

TABLA_DOCUMENTOS = "documentos"
COLUMNAS_DOCUMENTO = (
    "id,usuario_id,organizacion_id,nombre_archivo,hash_sha256,total_paginas,"
    "tamano_bytes,ruta_archivo,tipo_mime,archivado_en"
)


class DocumentoRepositorySupabase:
    """Implementa el puerto de documentos con RLS de usuario final."""

    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

    async def buscar_duplicado(self, usuario_id: UUID, hash_sha256: str) -> UUID | None:
        filas = await self._cliente.seleccionar(
            TABLA_DOCUMENTOS,
            "id",
            {
                "usuario_id": f"eq.{usuario_id}",
                "hash_sha256": f"eq.{hash_sha256}",
                "eliminado_en": "is.null",
            },
            limite=1,
        )
        return UUID(str(filas[0]["id"])) if filas else None

    async def crear(self, documento: Documento) -> None:
        await self._cliente.insertar(
            TABLA_DOCUMENTOS,
            {
                "id": str(documento.id),
                "usuario_id": str(documento.usuario_id),
                "organizacion_id": str(documento.organizacion_id),
                "nombre_archivo": documento.nombre_archivo,
                "hash_sha256": documento.hash_sha256,
                "total_paginas": documento.total_paginas,
                "tamano_bytes": documento.tamano_bytes,
                "tipo_mime": documento.tipo_mime,
                "modo_procesamiento": "navegador_local",
                "estado": "en_proceso",
            },
        )

    async def obtener(self, usuario_id: UUID, documento_id: UUID) -> Documento | None:
        filas = await self._cliente.seleccionar(
            TABLA_DOCUMENTOS,
            COLUMNAS_DOCUMENTO,
            {
                "id": f"eq.{documento_id}",
                "usuario_id": f"eq.{usuario_id}",
                "eliminado_en": "is.null",
            },
            limite=1,
        )
        return _a_documento(filas[0]) if filas else None

    async def confirmar_archivo(
        self,
        usuario_id: UUID,
        documento_id: UUID,
        ruta: str,
        tamano_bytes: int,
        tipo_mime: str,
    ) -> None:
        """Vincula el objeto archivado al documento.

        La escritura se **comprueba**: si el `PATCH` no toca ninguna fila,
        el documento no existe todavia (puede haberse borrado entre la
        lectura y la escritura) y confirmarlo seria reportar un archivado
        que no ocurrio.
        """
        filas = await self._cliente.actualizar(
            TABLA_DOCUMENTOS,
            {
                "id": f"eq.{documento_id}",
                "usuario_id": f"eq.{usuario_id}",
                "eliminado_en": "is.null",
            },
            {
                "ruta_archivo": ruta,
                "tamano_bytes": tamano_bytes,
                "tipo_mime": tipo_mime,
                "archivado_en": datetime.now(UTC).isoformat(),
            },
        )
        if filas == 0:
            raise NoEncontradoError("El documento ya no existe")


def _a_documento(fila: dict[str, Any]) -> Documento:
    archivado_en = fila.get("archivado_en")
    return Documento(
        id=UUID(str(fila["id"])),
        usuario_id=UUID(str(fila["usuario_id"])),
        organizacion_id=UUID(str(fila["organizacion_id"])),
        nombre_archivo=str(fila["nombre_archivo"]),
        hash_sha256=str(fila["hash_sha256"]),
        total_paginas=int(fila["total_paginas"] or 0),
        tamano_bytes=int(fila["tamano_bytes"] or 0),
        ruta_archivo=str(fila["ruta_archivo"]) if fila.get("ruta_archivo") else None,
        tipo_mime=str(fila.get("tipo_mime") or "application/pdf"),
        archivado_en=(datetime.fromisoformat(str(archivado_en)) if archivado_en else None),
    )
