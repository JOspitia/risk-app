"""Puerto de las plantillas de extraccion.

La plantilla es lo que el navegador usa para armar el prompt y el JSON
Schema: su `instruccion` dice que extraer y su `esquema` que campos exige.
Por eso el backend la necesita **antes** de validar el resultado: sin la
plantilla activa no hay contra que medir (HU-07, 7.3).

**Como se versiona.** La version es una **columna de la misma tabla**, no
una tabla aparte: cada edicion inserta una fila nueva con
`version = version_anterior + 1`, y las filas anteriores se conservan con
`activa = false`. Por eso la identidad de una plantilla es el par
**(organizacion_id, nombre)**: no hay columna que agrupe versiones, y el
nombre es lo que las agrupa (HU-11, S2).

El objeto vive aqui y no en `domain/entities/` porque es lo que el puerto
entrega y no tiene reglas de negocio propias: es un dato de la
organizacion.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID


@dataclass(frozen=True)
class PlantillaExtraccion:
    """Una fila de `plantillas_extraccion`: **una version** de una plantilla.

    `organizacion_id` nulo es la **plantilla del sistema**: la ve toda
    organizacion y es el respaldo de las que todavia no definieron la suya.
    No se edita desde la interfaz (SP-07).

    `activa` dice si esta version es la que esta en uso. Una plantilla
    puede quedarse **sin ninguna version activa** (EC-06): es un estado
    valido, y el analisis falla con 422 explicito cuando se usa.
    """

    id: UUID
    organizacion_id: UUID | None
    nombre: str
    version: int
    instruccion: str
    esquema: dict[str, Any]
    activa: bool = True
    creado_en: datetime | None = None


class PlantillaRepository(Protocol):
    """Las plantillas que el actor puede ver.

    La fila que devuelve la base ya viene filtrada por la politica de RLS:
    las de la organizacion del actor y la del sistema.
    """

    async def listar_activas(self) -> list[PlantillaExtraccion]:
        """Las versiones activas que el actor puede ver.

        Es lo que necesita el pipeline: la plantilla con la que se va a
        analizar.
        """
        ...

    async def listar_visibles(self) -> list[PlantillaExtraccion]:
        """Todas las versiones que el actor puede ver, activas o no.

        La diferencia con `listar_activas` no es academica: una plantilla de
        la organizacion **tapona** la del sistema aunque no tenga ninguna
        version activa (HU-11, S10). Para saber eso hay que ver las que no
        estan activas tambien.
        """
        ...

    async def obtener_por_id(self, plantilla_id: UUID) -> PlantillaExtraccion | None:
        """La version con ese identificador, o `None` si no se ve.

        "No se ve" y "no existe" son la misma respuesta: la politica de RLS
        ya filtro lo que es de otra organizacion (SP-06).
        """
        ...

    async def contar_analisis(self, plantilla_ids: Sequence[UUID]) -> dict[UUID, int]:
        """Cuantos analisis usaron cada version.

        El conteo es el de los analisis **que el actor puede ver**: lo
        decide la politica de RLS de `analisis_documentos`, no el codigo.
        """
        ...

    async def crear(
        self,
        *,
        organizacion_id: UUID,
        nombre: str,
        version: int,
        esquema: dict[str, Any],
        instruccion: str,
    ) -> PlantillaExtraccion:
        """Crea una version de una plantilla.

        La version y el `activa` los asigna el servidor: el cliente no los
        decide (CE-01, CE-02).
        """
        ...

    async def editar(
        self,
        *,
        plantilla_id: UUID,
        esquema: dict[str, Any],
        instruccion: str,
    ) -> PlantillaExtraccion:
        """Crea una version nueva y desactiva la que estaba activa.

        Es **una sola operacion atomica**: si la insercion falla, la version
        anterior sigue activa (CA-06). La atomicidad la garantiza la funcion
        de Postgres, no el backend (`SKILL.md` 6.1).
        """
        ...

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
        ...
