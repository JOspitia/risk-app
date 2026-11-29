"""Adaptador PostgREST del reanálisis (HU-10, T2).

La lectura va por PostgREST con el **JWT del usuario**: la politica de RLS
decide que filas son visibles, y no el codigo. Las dos tablas de analisis
tienen politica de lectura (`analisis_lectura` e `historial_lectura`), asi
que el actor puede leer las suyas.

La apertura del trabajo no es una escritura: es una operacion atomica que
hace la funcion de Postgres `abrir_reanalisis` (migracion 027), que
comprueba el permiso, la pertenencia, el archivo, el estado y la plantilla
**dentro de la transaccion**. Sus rechazos llegan como excepciones y aqui
se traducen al error de dominio que corresponde, como hace
`adapters/supabase/trabajos.py` con `abrir_trabajo`.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.adapters.supabase.cliente import ClienteDatos
from app.adapters.supabase.columnas import (
    COLUMNAS_ANALISIS,
    COLUMNAS_DOCUMENTO_REANALISIS,
)
from app.domain.errors import (
    ConflictoError,
    DocumentoEnProcesoError,
    DocumentoNoArchivadoError,
    ErrorDominio,
    ErrorInesperado,
    NoEncontradoError,
    PlantillaNoActivaError,
    PlantillaSinCambioError,
    ProhibidoError,
)
from app.domain.ports.reanalisis import (
    AnalisisVigente,
    DocumentoParaReanalisis,
    TrabajoReanalisis,
)

TABLA_DOCUMENTOS = "documentos"
TABLA_ANALISIS = "analisis_documentos"
TABLA_HISTORIAL = "analisis_historial"

# La funcion de Postgres que abre el trabajo de reanálisis.
NOMBRE_FUNCION_ABRIR_REANALISIS = "abrir_reanalisis"


class ReanalisisRepositorySupabase:
    """Implementa los puertos de reanálisis con el JWT del actor.

    Implementa tambien `AnalisisConsulta`: los dos analisis que se
    comparan se leen con las mismas consultas, asi que el mismo adaptador
    los sirve.
    """

    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

    async def documento(
        self,
        usuario_id: UUID,
        documento_id: UUID,
    ) -> DocumentoParaReanalisis | None:
        """El documento del actor, con su estado y su archivo archivado.

        El filtro por `usuario_id` y por `eliminado_en` es el del puerto: un
        documento de otra persona **no existe** para el actor (SP-10).
        """
        filas = await self._cliente.seleccionar(
            TABLA_DOCUMENTOS,
            COLUMNAS_DOCUMENTO_REANALISIS,
            {
                "id": f"eq.{documento_id}",
                "usuario_id": f"eq.{usuario_id}",
                "eliminado_en": "is.null",
            },
            limite=1,
        )
        return _a_documento(filas[0]) if filas else None

    async def analisis_vigente(self, documento_id: UUID) -> AnalisisVigente | None:
        """El analisis vigente del documento: uno por documento."""
        filas = await self._cliente.seleccionar(
            TABLA_ANALISIS,
            COLUMNAS_ANALISIS,
            {"documento_id": f"eq.{documento_id}"},
            limite=1,
        )
        return _a_analisis(filas[0]) if filas else None

    async def analisis_anterior(self, documento_id: UUID) -> AnalisisVigente | None:
        """El analisis que el vigente sustituyo.

        La entrada del historial se localiza por `reemplazado_por`: es la
        que apunta al analisis vigente que la sustituyo. Sin ese dato, el
        historial tendria mas de una entrada y la comparacion seria entre
        analisis que no se sustituyeron (EC-01).
        """
        vigente = await self.analisis_vigente(documento_id)
        if vigente is None:
            return None
        filas = await self._cliente.seleccionar(
            TABLA_HISTORIAL,
            COLUMNAS_ANALISIS,
            {
                "documento_id": f"eq.{documento_id}",
                "reemplazado_por": f"eq.{vigente.id}",
            },
            limite=1,
        )
        return _a_analisis(filas[0]) if filas else None

    async def abrir_trabajo(
        self,
        documento_id: UUID,
        plantilla_id: UUID,
        plantilla_version: int,
    ) -> TrabajoReanalisis:
        """Abre el trabajo de reanálisis (CA-03).

        La funcion comprueba el permiso, la pertenencia, el archivo, el
        estado, la plantilla activa y que la plantilla haya cambiado. Sus
        rechazos se traducen aqui al error de dominio que corresponde.
        """
        try:
            fila = await self._cliente.llamar_rpc(
                NOMBRE_FUNCION_ABRIR_REANALISIS,
                {
                    "p_documento_id": str(documento_id),
                    "p_plantilla_id": str(plantilla_id),
                    "p_plantilla_version": plantilla_version,
                },
            )
        except ErrorDominio as error:
            traducido = _error_de_la_funcion(error)
            if traducido is error:
                raise
            raise traducido from error
        if not isinstance(fila, dict):
            raise ErrorInesperado("No se pudo abrir el trabajo de reanálisis")
        return TrabajoReanalisis(
            id=UUID(str(fila["id"])),
            documento_id=UUID(str(fila["documento_id"])),
            tipo=str(fila.get("tipo") or "reanalisis"),
            estado=str(fila.get("estado") or "en_cola"),
        )


def _error_de_la_funcion(error: ErrorDominio) -> ErrorDominio:
    """Traduce el rechazo de la funcion al error de dominio que corresponde.

    La funcion rechaza con un codigo legible en el mensaje (`sin_permiso`,
    `documento_no_archivado`, ...). El transporte lo envuelve en un error
    generico, asi que el codigo se busca aqui.

    El error que no se reconoce se devuelve tal cual: un fallo que no
    conoce este codigo sigue siendo un fallo, y su detalle no se pierde.
    """
    detalle = getattr(error, "detalle", None) or str(error)
    if "sin_permiso" in detalle:
        return ProhibidoError(detalle)
    if "documento_no_encontrado" in detalle:
        return NoEncontradoError(detalle)
    if "documento_no_archivado" in detalle:
        return DocumentoNoArchivadoError()
    if "documento_no_completado" in detalle:
        return DocumentoEnProcesoError()
    if "trabajo_activo" in detalle:
        return ConflictoError("Ya existe un trabajo activo para este documento")
    if "plantilla_no_activa" in detalle:
        return PlantillaNoActivaError(detalle)
    if "documento_sin_analisis" in detalle:
        return ConflictoError("El documento no tiene un análisis anterior que reanalizar")
    if "plantilla_no_cambio" in detalle:
        return PlantillaSinCambioError()
    return error


def _a_documento(fila: dict[str, Any]) -> DocumentoParaReanalisis:
    """La fila de `documentos` al objeto del puerto."""
    organizacion_id = fila.get("organizacion_id")
    ruta_archivo = fila.get("ruta_archivo")
    return DocumentoParaReanalisis(
        id=UUID(str(fila["id"])),
        usuario_id=UUID(str(fila["usuario_id"])),
        organizacion_id=UUID(str(organizacion_id)) if organizacion_id else None,
        estado=str(fila.get("estado") or ""),
        ruta_archivo=str(ruta_archivo) if ruta_archivo else None,
    )


def _a_analisis(fila: dict[str, Any]) -> AnalisisVigente:
    """La fila de analisis, vigente o del historial, al objeto del puerto."""
    plantilla_id = fila.get("plantilla_id")
    plantilla_version = fila.get("plantilla_version")
    riesgos = fila.get("riesgos")
    return AnalisisVigente(
        id=UUID(str(fila["id"])),
        documento_id=UUID(str(fila["documento_id"])),
        plantilla_id=UUID(str(plantilla_id)) if plantilla_id else None,
        plantilla_version=int(plantilla_version) if plantilla_version is not None else None,
        riesgos=list(riesgos) if isinstance(riesgos, list) else [],
    )
