"""Adaptador PostgREST del portafolio y la gestion de riesgos (HU-13)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.adapters.supabase.cliente import ClienteDatos
from app.domain.errors import NoEncontradoError
from app.domain.ports.riesgos import RiesgoRepository

COLUMNAS_RIESGO = (
    "id,documento_id,analisis_id,clave,titulo,descripcion,confianza,evidencia,datos,"
    "detectado_en_analisis,estado,responsable,fecha_objetivo,decision,decision_fecha,"
    "notas,creado_en,actualizado_en,documentos!inner(nombre_archivo,servicio,version_servicio,"
    "nombre_evaluacion,owner_defecto_nombre,owner_defecto_email,fecha_vencimiento)"
)
COLUMNAS_HISTORIAL = (
    "id,riesgo_id,usuario_id,usuario_nombre,tipo,nota,estado_anterior,estado_nuevo,creado_en"
)
COLUMNAS_PENTEST = (
    "id,servicio,version_servicio,nombre_evaluacion,owner_defecto_nombre,"
    "owner_defecto_email,fecha_reporte,fecha_vencimiento"
)


class RiesgoRepositorySupabase(RiesgoRepository):
    """Consulta con JWT del actor; RLS hereda la visibilidad del documento."""

    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

    async def registrar_seguimiento_pentest(
        self,
        documento_id: UUID,
        riesgo_ids: list[UUID],
        nota: str,
        destinatarios: list[str],
    ) -> UUID:
        resultado = await self._cliente.llamar_rpc(
            "registrar_seguimiento_pentest",
            {
                "p_documento_id": str(documento_id),
                "p_riesgo_ids": [str(riesgo_id) for riesgo_id in riesgo_ids],
                "p_nota": nota,
                "p_destinatarios": destinatarios,
            },
        )
        return UUID(str(resultado))

    async def datos_seguimiento_pentest(
        self, documento_id: UUID, riesgo_ids: list[UUID]
    ) -> dict[str, Any]:
        documentos = await self._cliente.seleccionar(
            "documentos",
            "servicio,version_servicio,nombre_evaluacion,owner_defecto_nombre,owner_defecto_email",
            {"id": f"eq.{documento_id}", "eliminado_en": "is.null"},
            limite=1,
        )
        riesgos = await self._cliente.seleccionar(
            "riesgos",
            "id,clave,titulo",
            {
                "documento_id": f"eq.{documento_id}",
                "id": f"in.({','.join(str(riesgo_id) for riesgo_id in riesgo_ids)})",
                "detectado_en_analisis": "eq.true",
            },
            limite=200,
        )
        return {"documento": documentos[0] if documentos else {}, "riesgos": riesgos}

    async def actualizar_estado_correo_seguimiento(self, seguimiento_id: UUID, estado: str) -> None:
        await self._cliente.llamar_rpc(
            "actualizar_estado_correo_seguimiento",
            {"p_seguimiento_id": str(seguimiento_id), "p_estado": estado},
        )

    async def listar_seguimientos_pentest(self, documento_id: UUID | None) -> list[dict[str, Any]]:
        filtros = {"documento_id": f"eq.{documento_id}"} if documento_id else {}
        return await self._cliente.seleccionar(
            "seguimientos_pentest",
            "id,documento_id,usuario_id,nota,destinatarios,correo_estado,creado_en,"
            "documentos(servicio,version_servicio,nombre_evaluacion,nombre_archivo),"
            "seguimiento_pentest_riesgos(riesgo_id,riesgos(clave,titulo,datos))",
            filtros,
            orden="creado_en.desc",
            limite=200,
        )

    async def registrar_respuesta_riesgo(
        self, riesgo_id: UUID, ruta: str, nombre: str, tamano: int
    ) -> UUID:
        resultado = await self._cliente.llamar_rpc(
            "registrar_respuesta_riesgo",
            {
                "p_riesgo_id": str(riesgo_id),
                "p_ruta_archivo": ruta,
                "p_nombre_archivo": nombre,
                "p_tamano_bytes": tamano,
            },
        )
        return UUID(str(resultado))

    async def listar_respuestas_riesgo(self, riesgo_id: UUID) -> list[dict[str, Any]]:
        resultado = await self._cliente.llamar_rpc(
            "listar_respuestas_riesgo", {"p_riesgo_id": str(riesgo_id)}
        )
        return list(resultado or [])

    async def listar_respuestas_pentest(self, documento_id: UUID) -> list[dict[str, Any]]:
        return await self._cliente.seleccionar(
            "respuestas_riesgo",
            "id,nombre_archivo,ruta_archivo,tamano_bytes,creado_en,"
            "riesgos!inner(id,clave,titulo,datos,documento_id)",
            {"riesgos.documento_id": f"eq.{documento_id}"},
            orden="creado_en.desc",
            limite=500,
        )

    async def registrar_archivo_respuesta_pentest(
        self, documento_id: UUID, ruta: str, nombre: str, tamano: int
    ) -> UUID:
        resultado = await self._cliente.llamar_rpc(
            "registrar_archivo_respuesta_pentest",
            {
                "p_documento_id": str(documento_id),
                "p_ruta_archivo": ruta,
                "p_nombre_archivo": nombre,
                "p_tamano_bytes": tamano,
            },
        )
        return UUID(str(resultado))

    async def listar_archivos_respuesta_pentest(self, documento_id: UUID) -> list[dict[str, Any]]:
        resultado = await self._cliente.llamar_rpc(
            "listar_archivos_respuesta_pentest", {"p_documento_id": str(documento_id)}
        )
        return list(resultado or [])

    async def listar(
        self, filtros: dict[str, str], pagina: int, tamano: int
    ) -> tuple[list[dict[str, Any]], int]:
        return await self._cliente.seleccionar_paginado(
            "riesgos",
            COLUMNAS_RIESGO,
            filtros,
            orden="actualizado_en.desc",
            pagina=pagina,
            tamano=tamano,
        )

    async def listar_todos(self, filtros: dict[str, str]) -> list[dict[str, Any]]:
        filas: list[dict[str, Any]] = []
        pagina = 1
        while True:
            items, total = await self._cliente.seleccionar_paginado(
                "riesgos",
                COLUMNAS_RIESGO,
                filtros,
                orden="actualizado_en.desc",
                pagina=pagina,
                tamano=100,
            )
            filas.extend(items)
            if not items or len(filas) >= total:
                return filas
            pagina += 1

    async def obtener(self, riesgo_id: UUID) -> dict[str, Any] | None:
        filas = await self._cliente.seleccionar(
            "riesgos", COLUMNAS_RIESGO, {"id": f"eq.{riesgo_id}"}, limite=1
        )
        return filas[0] if filas else None

    async def actualizar_pentest(
        self, documento_id: UUID, cambios: dict[str, Any]
    ) -> dict[str, Any] | None:
        afectadas = await self._cliente.actualizar(
            "documentos",
            {"id": f"eq.{documento_id}", "eliminado_en": "is.null"},
            cambios,
        )
        if not afectadas:
            return None
        filas = await self._cliente.seleccionar(
            "documentos",
            COLUMNAS_PENTEST,
            {"id": f"eq.{documento_id}", "eliminado_en": "is.null"},
            limite=1,
        )
        return filas[0] if filas else None

    async def historial(self, riesgo_id: UUID) -> list[dict[str, Any]]:
        return await self._cliente.seleccionar(
            "riesgo_historial",
            COLUMNAS_HISTORIAL,
            {"riesgo_id": f"eq.{riesgo_id}"},
            orden="creado_en.desc,id.desc",
        )

    async def seguimientos_desde(
        self, riesgo_ids: list[UUID], desde: str
    ) -> dict[UUID, list[dict[str, Any]]]:
        if not riesgo_ids:
            return {}
        resultado: dict[UUID, list[dict[str, Any]]] = {riesgo_id: [] for riesgo_id in riesgo_ids}
        for inicio in range(0, len(riesgo_ids), 100):
            ids = ",".join(str(riesgo_id) for riesgo_id in riesgo_ids[inicio : inicio + 100])
            filas = await self._cliente.seleccionar(
                "riesgo_historial",
                COLUMNAS_HISTORIAL,
                {
                    "riesgo_id": f"in.({ids})",
                    "tipo": "eq.seguimiento",
                    "creado_en": f"gte.{desde}",
                },
                orden="creado_en.desc,id.desc",
            )
            for fila in filas:
                resultado.setdefault(UUID(str(fila["riesgo_id"])), []).append(fila)
        return resultado

    async def actualizar(
        self, riesgo_id: UUID, cambios: dict[str, Any], actor_id: UUID
    ) -> dict[str, Any]:
        anterior = await self.obtener(riesgo_id)
        if anterior is None:
            raise NoEncontradoError("El riesgo no existe")
        fila = await self._cliente.llamar_rpc(
            "actualizar_gestion_riesgo",
            {
                "p_riesgo_id": str(riesgo_id),
                "p_estado": cambios["estado"],
                "p_responsable": cambios["responsable"],
                "p_fecha_objetivo": cambios["fecha_objetivo"],
                "p_decision": cambios["decision"],
                "p_decision_fecha": cambios["decision_fecha"],
                "p_notas": cambios["notas"],
                "p_nota_historial": cambios["nota_historial"],
            },
        )
        if not isinstance(fila, dict):
            raise NoEncontradoError("El riesgo no existe")
        actualizada = await self.obtener(riesgo_id)
        if actualizada is None:
            raise NoEncontradoError("El riesgo no existe")
        return actualizada

    async def registrar_seguimiento(
        self, riesgo_id: UUID, nota: str, actor_id: UUID
    ) -> dict[str, Any]:
        fila = await self._cliente.llamar_rpc(
            "registrar_riesgo_seguimiento",
            {"p_riesgo_id": str(riesgo_id), "p_nota": nota},
        )
        if not isinstance(fila, dict):
            raise NoEncontradoError("El riesgo no existe")
        return fila
