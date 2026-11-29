"""Repositorio de documentos sobre PostgREST y el JWT del actor."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.adapters.supabase.cliente import ClienteDatos
from app.domain.entities.documento import Documento
from app.domain.errors import (
    ErrorDominio,
    ErrorInesperado,
    NoEncontradoError,
    ProhibidoError,
)
from app.domain.ports.documentos import AnalisisAPersistir

TABLA_DOCUMENTOS = "documentos"
COLUMNAS_DOCUMENTO = (
    "id,usuario_id,organizacion_id,nombre_archivo,hash_sha256,total_paginas,"
    "tamano_bytes,ruta_archivo,tipo_mime,archivado_en"
)

# La funcion de Postgres que persiste el resultado en una sola transaccion.
NOMBRE_FUNCION_GUARDAR_ANALISIS = "guardar_analisis"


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


class AnalisisRepositorySupabase:
    """Implementa el puerto de analisis con la funcion RPC `guardar_analisis`.

    La RPC es `security definer` y hace la unidad de trabajo completa:
    documento, bloques, analisis e historial, y el cierre del trabajo si
    existe (CA-08 y ADR-29).
    """

    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

    async def guardar(self, analisis: AnalisisAPersistir) -> UUID:
        """Persiste el resultado y devuelve el identificador del analisis."""
        try:
            resultado = await self._cliente.llamar_rpc(
                NOMBRE_FUNCION_GUARDAR_ANALISIS,
                {
                    "p_documento_id": str(analisis.documento_id),
                    "p_plantilla_id": str(analisis.plantilla_id),
                    "p_plantilla_version": analisis.plantilla_version,
                    "p_modelo": analisis.modelo,
                    "p_total_bloques": analisis.total_bloques,
                    "p_resumen_ejecutivo": analisis.resumen_ejecutivo,
                    "p_riesgos": analisis.riesgos,
                    "p_resumenes": analisis.resumenes,
                    "p_bloques": analisis.bloques,
                },
            )
        except ErrorInesperado as error:
            raise _error_de_la_funcion(error) from error
        return UUID(str(resultado))


def _error_de_la_funcion(error: ErrorInesperado) -> ErrorDominio:
    """Traduce el rechazo de la funcion al error de dominio que corresponde.

    La funcion comprueba la pertenencia del documento y el permiso dentro
    de su cuerpo. Sus errores llegan aqui como un error generico, porque el
    mapa de codigos de funcion vive en el cliente de PostgREST, que no es de
    este modulo. Aqui se separan los dos rechazos que el caso de uso puede
    encontrar: el documento que no es del actor y el permiso que falta.
    """
    detalle = error.detalle or ""
    if "documento no encontrado" in detalle:
        return NoEncontradoError(detalle)
    if "sin permiso" in detalle:
        return ProhibidoError(detalle)
    return error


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
