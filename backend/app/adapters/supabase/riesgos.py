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
    "notas,creado_en,actualizado_en,documentos(nombre_archivo)"
)
COLUMNAS_HISTORIAL = "id,riesgo_id,usuario_id,tipo,nota,estado_anterior,estado_nuevo,creado_en"


class RiesgoRepositorySupabase(RiesgoRepository):
    """Consulta con JWT del actor; RLS hereda la visibilidad del documento."""

    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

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
