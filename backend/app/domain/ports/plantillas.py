"""Puerto de lectura de las plantillas de extraccion.

La plantilla es lo que el navegador usa para armar el prompt y el JSON
Schema: su `instruccion` dice que extraer y su `esquema` que campos exige.
Por eso el backend la necesita **antes** de validar el resultado: sin la
plantilla activa no hay contra que medir (HU-07, 7.3).

El objeto vive aqui y no en `domain/entities/` porque es lo que el puerto
entrega y no tiene reglas de negocio propias: es un dato de la
organizacion.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID


@dataclass(frozen=True)
class PlantillaExtraccion:
    """La plantilla activa de una organizacion.

    `organizacion_id` nulo es la **plantilla del sistema**: la ve toda
    organizacion y es el respaldo de las que todavia no definieron la suya.
    """

    id: UUID
    organizacion_id: UUID | None
    nombre: str
    version: int
    instruccion: str
    esquema: dict[str, Any]


class PlantillaRepository(Protocol):
    """Las plantillas activas que el actor puede ver.

    La fila que devuelve la base ya viene filtrada por la politica de RLS:
    las de la organizacion del actor y la del sistema.
    """

    async def listar_activas(self) -> list[PlantillaExtraccion]: ...
