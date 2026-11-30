"""Adaptador PostgREST de trabajos, siempre con el JWT del usuario."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.adapters.supabase.cliente import ClienteDatos
from app.domain.errors import (
    ConflictoError,
    ErrorInesperado,
    NoEncontradoError,
    ProhibidoError,
)

TABLA = "trabajos"
TABLA_DOCUMENTOS = "documentos"
COLUMNAS_DOCUMENTO = (
    "id,nombre_archivo,servicio,version_servicio,nombre_evaluacion,"
    "owner_defecto_nombre,fecha_reporte,fecha_vencimiento"
)
COLUMNAS = (
    "id,documento_id,usuario_id,tipo,estado,progreso,paso_actual,modo,"
    "iniciado_en,finalizado_en,duracion_ms,ultimo_latido_en,error_mensaje,creado_en"
)


class TrabajoRepositorySupabase:
    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

    async def crear(self, documento_id: UUID, usuario_id: UUID) -> dict[str, Any]:
        try:
            fila = await self._cliente.llamar_rpc(
                "abrir_trabajo", {"p_documento_id": str(documento_id)}
            )
        except ErrorInesperado as error:
            if "trabajo_activo" in (error.detalle or ""):
                raise ConflictoError("Ya existe un trabajo activo para este documento") from error
            if "limite_reintentos" in (error.detalle or ""):
                raise ConflictoError(
                    "Se alcanzó el límite de tres reintentos para este documento"
                ) from error
            if "documento_no_encontrado" in (error.detalle or ""):
                raise NoEncontradoError("El documento no existe") from error
            raise
        if not isinstance(fila, dict):
            raise ErrorInesperado("No se pudo abrir el trabajo")
        return fila

    async def obtener(self, trabajo_id: UUID) -> dict[str, Any] | None:
        try:
            fila = await self._cliente.llamar_rpc(
                "consultar_trabajo", {"p_trabajo_id": str(trabajo_id)}
            )
        except ErrorInesperado as error:
            detalle = error.detalle or ""
            if "sin_permiso" in detalle:
                raise ProhibidoError("Falta el permiso documentos.ver") from error
            if "trabajo_no_encontrado" in detalle:
                raise NoEncontradoError("El trabajo no existe") from error
            if "trabajo_no_pertenece" in detalle:
                raise NoEncontradoError("El trabajo no existe") from error
            raise
        if not isinstance(fila, dict):
            return None
        await self._adjuntar_metadatos_documento([fila])
        return fila

    async def listar(self, usuario_id: UUID, limite: int) -> list[dict[str, Any]]:
        filas = await self._cliente.seleccionar(
            TABLA,
            COLUMNAS,
            {"usuario_id": f"eq.{usuario_id}", "eliminado_en": "is.null"},
            orden="creado_en.desc",
            limite=limite,
        )
        interrumpidos = await self._cliente.seleccionar(
            TABLA,
            "documento_id",
            {
                "usuario_id": f"eq.{usuario_id}",
                "estado": "eq.interrumpido",
                "eliminado_en": "is.null",
            },
            limite=1000,
        )
        reintentos_por_documento: dict[str, int] = {}
        for anterior in interrumpidos:
            documento_id = str(anterior["documento_id"])
            reintentos_por_documento[documento_id] = (
                reintentos_por_documento.get(documento_id, 0) + 1
            )
        trabajos: list[dict[str, Any]] = []
        for fila in filas:
            fila["actividades"] = []
            # El límite se muestra en la interfaz y se vuelve a imponer de
            # forma atómica por `abrir_trabajo`; este conteo solo informa.
            fila["reintentos_reanudacion"] = reintentos_por_documento.get(
                str(fila["documento_id"]), 0
            )
            if fila["estado"] in ("en_cola", "en_proceso"):
                # Consultar también detecta expiraciones perezosas. Solo los
                # trabajos activos requieren esta operación adicional.
                trabajo_actualizado = await self.obtener(UUID(str(fila["id"])))
                if trabajo_actualizado is not None:
                    fila = trabajo_actualizado
            trabajos.append(fila)
        await self._adjuntar_metadatos_documento(trabajos)
        return trabajos

    async def _adjuntar_metadatos_documento(self, trabajos: list[dict[str, Any]]) -> None:
        """Añade datos visibles del pentest sin exponer identificadores en la UI."""
        documento_ids = list(dict.fromkeys(str(fila["documento_id"]) for fila in trabajos))
        if not documento_ids:
            return
        documentos = await self._cliente.seleccionar(
            TABLA_DOCUMENTOS,
            COLUMNAS_DOCUMENTO,
            {"id": f"in.({','.join(documento_ids)})", "eliminado_en": "is.null"},
            limite=len(documento_ids),
        )
        por_id = {str(documento["id"]): documento for documento in documentos}
        for trabajo in trabajos:
            documento = por_id.get(str(trabajo["documento_id"]), {})
            for campo in (
                "nombre_archivo",
                "servicio",
                "version_servicio",
                "nombre_evaluacion",
                "owner_defecto_nombre",
                "fecha_reporte",
                "fecha_vencimiento",
            ):
                trabajo[campo] = documento.get(campo)

    async def reportar(self, trabajo_id: UUID, reporte: dict[str, Any]) -> dict[str, Any]:
        try:
            fila = await self._cliente.llamar_rpc(
                "reportar_trabajo",
                {"p_trabajo_id": str(trabajo_id), "p_reporte": reporte},
            )
        except ErrorInesperado as error:
            detalle = error.detalle or ""
            if "trabajo_cerrado" in detalle:
                raise ConflictoError("El trabajo ya está cerrado") from error
            if "trabajo_no_pertenece" in detalle:
                from app.domain.errors import ProhibidoError

                raise ProhibidoError("El trabajo no pertenece al usuario") from error
            raise
        if not isinstance(fila, dict):
            raise ErrorInesperado("No se pudo registrar el progreso")
        return fila
