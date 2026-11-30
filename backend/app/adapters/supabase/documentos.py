"""Repositorio de documentos sobre PostgREST y el JWT del actor."""

from __future__ import annotations

from datetime import UTC, date, datetime
from ipaddress import ip_address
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
from app.domain.ports.documentos import (
    AnalisisAPersistir,
    AnalisisGuardado,
    BloqueDocumento,
    CriterioListado,
    PaginaBloques,
    PaginaDocumentos,
    ResumenBloque,
    TrabajoDocumento,
)

TABLA_DOCUMENTOS = "documentos"
TABLA_ANALISIS = "analisis_documentos"
TABLA_BLOQUES = "bloques"
TABLA_TRABAJOS = "trabajos"
COLUMNAS_DOCUMENTO = (
    "id,usuario_id,organizacion_id,nombre_archivo,hash_sha256,total_paginas,"
    "tamano_bytes,ruta_archivo,tipo_mime,archivado_en,estado,error_mensaje,"
    "creado_en,actualizado_en,servicio,version_servicio,nombre_evaluacion,"
    "owner_defecto_nombre,owner_defecto_email,fecha_reporte,fecha_vencimiento,pentest_origen_id"
)
COLUMNAS_ANALISIS = (
    "documento_id,total_bloques,resumen_ejecutivo,riesgos,resumenes,plantilla_version"
)
COLUMNAS_BLOQUE = "indice,pagina_inicio,pagina_fin,resumen,datos_estructurados"
COLUMNAS_TRABAJO = (
    "id,estado,progreso,paso_actual,duracion_ms,error_mensaje,iniciado_en,finalizado_en"
)

# La funcion de Postgres que persiste el resultado en una sola transaccion.
NOMBRE_FUNCION_GUARDAR_ANALISIS = "guardar_analisis"
NOMBRE_FUNCION_ELIMINAR_DOCUMENTO = "eliminar_documento"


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
                "servicio": documento.servicio,
                "version_servicio": documento.version_servicio,
                "nombre_evaluacion": documento.nombre_evaluacion,
                "owner_defecto_nombre": documento.owner_defecto_nombre,
                "owner_defecto_email": documento.owner_defecto_email,
                "fecha_reporte": documento.fecha_reporte.isoformat()
                if documento.fecha_reporte
                else None,
                "fecha_vencimiento": documento.fecha_vencimiento.isoformat()
                if documento.fecha_vencimiento
                else None,
                "pentest_origen_id": str(documento.pentest_origen_id)
                if documento.pentest_origen_id
                else None,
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

    async def obtener_visible(self, documento_id: UUID) -> Documento | None:
        """El documento, si el actor puede verlo.

        El filtro es **el de la RLS**, no el de `usuario_id`: quien puede
        verlo es quien tiene el permiso, la organizacion o un documento
        compartido. Si la RLS no deja pasar la fila, aqui no hay documento, y
        el caso de uso responde 404: la respuesta no confirma que ese
        identificador exista (SP-02).
        """
        filas = await self._cliente.seleccionar(
            TABLA_DOCUMENTOS,
            COLUMNAS_DOCUMENTO,
            {"id": f"eq.{documento_id}", "eliminado_en": "is.null"},
            limite=1,
        )
        return _a_documento(filas[0]) if filas else None

    async def listar(self, criterio: CriterioListado) -> PaginaDocumentos:
        """Una pagina de documentos visibles y el total de los visibles.

        El ambito lo decide el caso de uso y llega aqui ya resuelto:
        `usuario_id` para lo propio, `organizacion_id` para lo de la
        organizacion. Lo que la persona puede ver lo sigue decidiendo la RLS.
        """
        filtros: dict[str, str] = {"eliminado_en": "is.null"}
        if criterio.estado is not None:
            filtros["estado"] = f"eq.{criterio.estado}"
        if criterio.usuario_id is not None:
            filtros["usuario_id"] = f"eq.{criterio.usuario_id}"
        if criterio.organizacion_id is not None:
            filtros["organizacion_id"] = f"eq.{criterio.organizacion_id}"
        if criterio.plantilla_id is not None:
            documentos = await self._documentos_de_plantilla(criterio.plantilla_id)
            if not documentos:
                return PaginaDocumentos(documentos=[], total=0)
            filtros["id"] = "in.(" + ",".join(str(d) for d in documentos) + ")"

        filas, total = await self._cliente.seleccionar_paginado(
            TABLA_DOCUMENTOS,
            COLUMNAS_DOCUMENTO,
            filtros,
            orden="creado_en.desc",
            pagina=criterio.pagina,
            tamano=criterio.tamano,
        )
        return PaginaDocumentos(
            documentos=[_a_documento(fila) for fila in filas],
            total=total,
        )

    async def _documentos_de_plantilla(self, plantilla_id: UUID) -> list[UUID]:
        """Los documentos que se analizaron con una plantilla.

        El filtro por plantilla no puede ir en la consulta de `documentos`: la
        plantilla vive en el analisis. Se pregunta al analisis (con la misma
        RLS) y se filtra por los documentos que salieron de ahi.
        """
        documentos: dict[UUID, None] = {}
        for tabla in (TABLA_ANALISIS, "analisis_historial"):
            filas = await self._cliente.seleccionar(
                tabla,
                "documento_id",
                {"plantilla_id": f"eq.{plantilla_id}"},
                limite=1000,
            )
            for fila in filas:
                documentos[UUID(str(fila["documento_id"]))] = None
        return list(documentos)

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

    async def eliminar(
        self,
        documento_id: UUID,
        ip: str | None,
        user_agent: str | None,
    ) -> None:
        """Marca el documento como eliminado y limpia todos sus dependientes en una RPC."""
        try:
            ip_auditoria = str(ip_address(ip)) if ip is not None else None
        except ValueError:
            # Test clients, proxies mal configurados y hosts internos no
            # validos no deben revertir la eliminacion por una columna inet.
            ip_auditoria = None
        try:
            await self._cliente.llamar_rpc(
                NOMBRE_FUNCION_ELIMINAR_DOCUMENTO,
                {
                    "p_documento_id": str(documento_id),
                    "p_ip": ip_auditoria,
                    "p_user_agent": user_agent,
                },
            )
        except ErrorInesperado as error:
            detalle = error.detalle or ""
            if "documento_no_encontrado" in detalle:
                raise NoEncontradoError("El documento no existe") from error
            if "sin_permiso_eliminar_documento" in detalle:
                raise ProhibidoError("No tiene permiso para eliminar este documento") from error
            raise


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

    async def obtener(self, documento_id: UUID) -> AnalisisGuardado | None:
        """El analisis persistido, si existe y el actor puede verlo.

        La RLS de `analisis_documentos` deja pasar lo que el actor puede ver
        del documento. Si no hay analisis (documento en proceso, o en error),
        aqui no hay nada: el caso de uso responde 404 (SP-11 y SP-12).
        """
        filas = await self._cliente.seleccionar(
            TABLA_ANALISIS,
            COLUMNAS_ANALISIS,
            {"documento_id": f"eq.{documento_id}"},
            limite=1,
        )
        if not filas:
            return None
        fila = filas[0]
        resumenes = fila.get("resumenes")
        return AnalisisGuardado(
            documento_id=UUID(str(fila["documento_id"])),
            total_bloques=int(fila.get("total_bloques") or 0),
            resumen_ejecutivo=(
                str(fila["resumen_ejecutivo"]) if fila.get("resumen_ejecutivo") else None
            ),
            riesgos=list(fila.get("riesgos") or []),
            resumenes=[
                ResumenBloque(
                    indice=int(resumen.get("indice", 0)),
                    paginas=str(resumen.get("paginas", "")),
                    resumen=str(resumen.get("resumen", "")),
                )
                for resumen in (resumenes if isinstance(resumenes, list) else [])
            ],
            plantilla_version=(
                int(fila["plantilla_version"]) if fila.get("plantilla_version") else None
            ),
        )


class BloqueRepositorySupabase:
    """Los bloques del documento: de que pagina salio cada dato (CA-09)."""

    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

    async def listar(
        self,
        documento_id: UUID,
        pagina: int,
        tamano: int,
    ) -> PaginaBloques:
        filas, total = await self._cliente.seleccionar_paginado(
            TABLA_BLOQUES,
            COLUMNAS_BLOQUE,
            {"documento_id": f"eq.{documento_id}"},
            orden="indice.asc",
            pagina=pagina,
            tamano=tamano,
        )
        return PaginaBloques(
            bloques=[
                BloqueDocumento(
                    indice=int(fila.get("indice", 0)),
                    paginas=f"{fila.get('pagina_inicio')}-{fila.get('pagina_fin')}",
                    resumen=str(fila.get("resumen") or ""),
                    datos=list(fila.get("datos_estructurados") or []),
                )
                for fila in filas
            ],
            total=total,
        )


class TrabajoDocumentoRepositorySupabase:
    """El ultimo trabajo de un documento: el avance de su analisis (CA-10).

    Un documento puede tener varios trabajos, uno por intento. El que cuenta
    es **el ultimo**: el de `creado_en` mas reciente.
    """

    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

    async def ultimo_trabajo(self, documento_id: UUID) -> TrabajoDocumento | None:
        filas = await self._cliente.seleccionar(
            TABLA_TRABAJOS,
            COLUMNAS_TRABAJO,
            {"documento_id": f"eq.{documento_id}", "eliminado_en": "is.null"},
            orden="creado_en.desc",
            limite=1,
        )
        if not filas:
            return None
        fila = filas[0]
        return TrabajoDocumento(
            id=UUID(str(fila["id"])),
            estado=str(fila.get("estado") or ""),
            progreso=int(fila.get("progreso") or 0),
            paso_actual=(str(fila["paso_actual"]) if fila.get("paso_actual") else None),
            duracion_ms=(int(fila["duracion_ms"]) if fila.get("duracion_ms") else None),
            error_mensaje=(str(fila["error_mensaje"]) if fila.get("error_mensaje") else None),
            iniciado_en=_fecha(fila.get("iniciado_en")),
            finalizado_en=_fecha(fila.get("finalizado_en")),
        )


def _fecha(valor: Any) -> datetime | None:
    """La fecha de una fila, si viene."""
    if not valor:
        return None
    return datetime.fromisoformat(str(valor))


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
    organizacion_id = fila.get("organizacion_id")
    return Documento(
        id=UUID(str(fila["id"])),
        usuario_id=UUID(str(fila["usuario_id"])),
        organizacion_id=(UUID(str(organizacion_id)) if organizacion_id is not None else None),
        nombre_archivo=str(fila["nombre_archivo"]),
        hash_sha256=str(fila["hash_sha256"]),
        total_paginas=int(fila["total_paginas"] or 0),
        tamano_bytes=int(fila["tamano_bytes"] or 0),
        ruta_archivo=str(fila["ruta_archivo"]) if fila.get("ruta_archivo") else None,
        tipo_mime=str(fila.get("tipo_mime") or "application/pdf"),
        archivado_en=(datetime.fromisoformat(str(archivado_en)) if archivado_en else None),
        estado=str(fila.get("estado") or "en_proceso"),
        error_mensaje=(str(fila["error_mensaje"]) if fila.get("error_mensaje") else None),
        creado_en=_fecha(fila.get("creado_en")),
        actualizado_en=_fecha(fila.get("actualizado_en")),
        servicio=str(fila["servicio"]) if fila.get("servicio") else None,
        version_servicio=str(fila["version_servicio"]) if fila.get("version_servicio") else None,
        nombre_evaluacion=str(fila["nombre_evaluacion"]) if fila.get("nombre_evaluacion") else None,
        owner_defecto_nombre=str(fila["owner_defecto_nombre"])
        if fila.get("owner_defecto_nombre")
        else None,
        owner_defecto_email=str(fila["owner_defecto_email"])
        if fila.get("owner_defecto_email")
        else None,
        fecha_reporte=(
            date.fromisoformat(str(fila["fecha_reporte"])) if fila.get("fecha_reporte") else None
        ),
        fecha_vencimiento=(
            date.fromisoformat(str(fila["fecha_vencimiento"]))
            if fila.get("fecha_vencimiento")
            else None
        ),
        pentest_origen_id=(
            UUID(str(fila["pentest_origen_id"])) if fila.get("pentest_origen_id") else None
        ),
    )
