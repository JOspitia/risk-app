"""Adaptador de salida de las plantillas de extraccion.

La lectura va por PostgREST con el **JWT del usuario**: la politica de RLS
decide que filas son visibles (las de la organizacion del actor y la del
sistema), y no el codigo.

El repositorio mapea filas, no politicas: el permiso se comprueba en el caso
de uso (`SKILL.md` 9.1).

**Las escrituras de versionado van por RPC.** Editar una plantilla es
desactivar la version activa e insertar la nueva: si eso fueran dos
peticiones, un fallo en la segunda dejaria la plantilla sin version activa.
La atomicidad la garantiza la funcion de Postgres (`SKILL.md` 6.1), y la
funcion comprueba el permiso **en su cuerpo** (ADR-30, ADR-37).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from app.adapters.supabase.cliente import ClienteDatos
from app.adapters.supabase.columnas import COLUMNAS_PLANTILLA
from app.domain.errors import (
    ErrorInesperado,
    NoEncontradoError,
    ProhibidoError,
)
from app.domain.ports.plantillas import PlantillaExtraccion

TABLA_PLANTILLAS = "plantillas_extraccion"

# Las tablas donde queda registrado que analisis uso una version. Las dos se
# cuentan: un analisis que se sustituyo por un reananalisis sigue siendo un
# analisis que uso esa version (CA-07, S11).
TABLAS_DE_ANALISIS = ("analisis_documentos", "analisis_historial")

# Las funciones RPC de la base que versionan una plantilla.
NOMBRE_FUNCION_EDITAR = "editar_plantilla"
NOMBRE_FUNCION_CAMBIAR_ACTIVA = "cambiar_version_activa"

# Las marcas con que la funcion de Postgres rechaza una operacion. Cada una
# tiene su error de dominio, con su propio status: la funcion dice que paso,
# y aqui se traduce a la respuesta de la API (`adapters/supabase/trabajos.py`
# hace lo mismo con las suyas).
MARCA_PLANTILLA_NO_ENCONTRADA = "plantilla_no_encontrada"
MARCA_PLANTILLA_DEL_SISTEMA = "plantilla_del_sistema"
MARCA_VERSION_NO_ENCONTRADA = "version_no_encontrada"
MARCA_SIN_PERMISO = "sin_permiso_editar_plantilla"


class PlantillaRepositorySupabase:
    """Implementa el puerto de plantillas con RLS de usuario final."""

    def __init__(self, cliente: ClienteDatos) -> None:
        self._cliente = cliente

    async def listar_activas(self) -> list[PlantillaExtraccion]:
        """Las plantillas activas que el actor puede ver.

        El filtro de `organizacion_id` **no** se pone aqui: la politica de
        RLS ya deja pasar las de la organizacion del actor y la del
        sistema, y anadir un filtro en el codigo seria una segunda regla
        distinta de la misma decision.
        """
        filas = await self._cliente.seleccionar(
            TABLA_PLANTILLAS,
            COLUMNAS_PLANTILLA,
            {
                "activa": "eq.true",
                "eliminado_en": "is.null",
            },
            orden="version.desc",
        )
        return [_a_plantilla(fila) for fila in filas]

    async def listar_visibles(self) -> list[PlantillaExtraccion]:
        """Todas las versiones visibles, activas o no.

        La diferencia con `listar_activas` no es academica: una plantilla de
        la organizacion **tapona** la del sistema aunque ninguna de sus
        versiones este activa, y para saber eso hay que ver tambien las que
        no lo estan (HU-11, S10).
        """
        filas = await self._cliente.seleccionar(
            TABLA_PLANTILLAS,
            COLUMNAS_PLANTILLA,
            {"eliminado_en": "is.null"},
            orden="version.desc",
        )
        return [_a_plantilla(fila) for fila in filas]

    async def obtener_por_id(self, plantilla_id: UUID) -> PlantillaExtraccion | None:
        """La version con ese identificador, o `None` si no se ve.

        "No se ve" y "no existe" son la misma respuesta: la politica de RLS
        ya filtro lo que es de otra organizacion (SP-06).
        """
        filas = await self._cliente.seleccionar(
            TABLA_PLANTILLAS,
            COLUMNAS_PLANTILLA,
            {"id": f"eq.{plantilla_id}", "eliminado_en": "is.null"},
            limite=1,
        )
        if not filas:
            return None
        return _a_plantilla(filas[0])

    async def contar_analisis(self, plantilla_ids: Sequence[UUID]) -> dict[UUID, int]:
        """Cuantos analisis usaron cada version.

        El conteo es el de los analisis **que el actor puede ver**: lo decide
        la politica de RLS de `analisis_documentos`, no el codigo.
        """
        if not plantilla_ids:
            return {}
        ids = ",".join(str(plantilla_id) for plantilla_id in plantilla_ids)
        conteo: dict[UUID, int] = {}
        for tabla in TABLAS_DE_ANALISIS:
            filas = await self._cliente.seleccionar(
                tabla,
                "plantilla_id",
                {"plantilla_id": f"in.({ids})"},
            )
            for fila in filas:
                identificador = fila.get("plantilla_id")
                if identificador is None:
                    continue
                clave = UUID(str(identificador))
                conteo[clave] = conteo.get(clave, 0) + 1
        return conteo

    async def crear(
        self,
        *,
        organizacion_id: UUID,
        nombre: str,
        version: int,
        esquema: dict[str, Any],
        instruccion: str,
    ) -> PlantillaExtraccion:
        """Crea la version 1 de una plantilla, activa.

        El identificador lo genera el backend para poder devolver la fila
        que se creo: la base tambien lo sabe hacer, pero entonces habria que
        leerla otra vez para conocerla.
        """
        plantilla_id = uuid4()
        await self._cliente.insertar(
            TABLA_PLANTILLAS,
            {
                "id": str(plantilla_id),
                "organizacion_id": str(organizacion_id),
                "nombre": nombre,
                "version": version,
                "esquema": esquema,
                "instruccion": instruccion,
                "activa": True,
            },
        )
        creada = await self.obtener_por_id(plantilla_id)
        if creada is None:  # pragma: no cover - la fila se acaba de insertar
            raise ErrorInesperado("No se pudo leer la plantilla que se creo")
        return creada

    async def editar(
        self,
        *,
        plantilla_id: UUID,
        esquema: dict[str, Any],
        instruccion: str,
    ) -> PlantillaExtraccion:
        """Crea la version nueva y desactiva la que estaba activa.

        Es **una sola operacion atomica**: si la insercion falla, la version
        anterior sigue activa (CA-06).
        """
        fila = await self._llamar(
            NOMBRE_FUNCION_EDITAR,
            {
                "p_plantilla_id": str(plantilla_id),
                "p_esquema": esquema,
                "p_instruccion": instruccion,
            },
        )
        return _a_plantilla(fila)

    async def cambiar_version_activa(
        self,
        *,
        plantilla_id: UUID,
        version: int,
        activar: bool,
    ) -> PlantillaExtraccion:
        """Activa o desactiva una version de la plantilla.

        Tambien es una sola operacion atomica: activar es desactivar la que
        estaba activa y activar la elegida (SP-10).
        """
        fila = await self._llamar(
            NOMBRE_FUNCION_CAMBIAR_ACTIVA,
            {
                "p_plantilla_id": str(plantilla_id),
                "p_version": version,
                "p_activar": activar,
            },
        )
        return _a_plantilla(fila)

    async def _llamar(self, funcion: str, cuerpo: dict[str, Any]) -> dict[str, Any]:
        """La RPC, con sus rechazos traducidos a errores de dominio.

        La funcion de Postgres decide que paso y lo dice con una marca; aqui
        esa marca se traduce al error que le corresponde. Los errores de
        dominio **no se reenvuelven**: cada uno conserva su status y su
        codigo (`SKILL.md` 12.6).
        """
        try:
            fila = await self._cliente.llamar_rpc(funcion, cuerpo)
        except ErrorInesperado as error:
            detalle = error.detalle or ""
            if MARCA_PLANTILLA_NO_ENCONTRADA in detalle:
                raise NoEncontradoError("La plantilla no existe") from error
            if MARCA_PLANTILLA_DEL_SISTEMA in detalle:
                raise ProhibidoError(
                    "Las plantillas del sistema no se editan desde la interfaz"
                ) from error
            if MARCA_VERSION_NO_ENCONTRADA in detalle:
                raise NoEncontradoError("La version de la plantilla no existe") from error
            if MARCA_SIN_PERMISO in detalle:
                raise ProhibidoError("Falta el permiso 'plantillas.editar'") from error
            raise
        if not isinstance(fila, dict):
            raise ErrorInesperado("La operacion no devolvio la plantilla")
        return fila


def _a_plantilla(fila: dict[str, Any]) -> PlantillaExtraccion:
    """La fila de `plantillas_extraccion` al objeto del puerto."""
    organizacion_id = fila.get("organizacion_id")
    esquema = fila.get("esquema")
    return PlantillaExtraccion(
        id=UUID(str(fila["id"])),
        organizacion_id=UUID(str(organizacion_id)) if organizacion_id else None,
        nombre=str(fila.get("nombre") or ""),
        version=int(fila.get("version") or 1),
        instruccion=str(fila.get("instruccion") or ""),
        esquema=dict(esquema) if isinstance(esquema, dict) else {},
        activa=bool(fila.get("activa", True)),
        creado_en=_a_instante(fila.get("creado_en")),
    )


def _a_instante(valor: Any) -> datetime | None:
    """La columna de tiempo, como instante con zona horaria.

    PostgREST puede devolverla como texto ISO-8601; el dominio la quiere
    como `datetime`.
    """
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor
    try:
        return datetime.fromisoformat(str(valor))
    except ValueError:  # pragma: no cover - la base devuelve un ISO-8601
        return None
