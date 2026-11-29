"""Caso de uso de la plantilla activa de la organizacion.

La plantilla es lo que el navegador usa para armar el prompt y el JSON
Schema (HU-07, 7.3). Por eso se consulta **antes** de analizar: sin la
plantilla activa no hay contra que medir el resultado.

**Que plantilla es la activa.** Gana la de la organizacion; si la
organizacion no tiene ninguna, gana la **del sistema** (la de
`organizacion_id` nula), que es el respaldo de las organizaciones que todavia
no definieron la suya. Sin ninguna de las dos, no hay plantilla activa.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.application.audit.contexto import AuditContext
from app.domain.errors import PlantillaActivaInexistenteError
from app.domain.ports.plantillas import PlantillaExtraccion, PlantillaRepository

# El permiso para **ver** las plantillas disponibles. Lo tienen los tres roles.
PERMISO_VER_PLANTILLAS = "plantillas.ver"


@dataclass(frozen=True)
class PlantillaActivaDTO:
    """La plantilla que el navegador usa para armar el prompt y el esquema."""

    plantilla_id: UUID
    version: int
    instruccion: str
    esquema: dict[str, Any]


@dataclass(frozen=True)
class ConsultarPlantillaActiva:
    """La plantilla activa de la organizacion del actor."""

    plantillas: PlantillaRepository

    async def ejecutar(self, ctx: AuditContext) -> PlantillaActivaDTO:
        """La plantilla activa, o 404 si la organizacion no tiene ninguna."""
        ctx.exige(PERMISO_VER_PLANTILLAS)
        organizacion_id = ctx.organizacion_id
        if organizacion_id is None:  # pragma: no cover - `ctx.exige` ya lo impide
            raise PlantillaActivaInexistenteError()

        candidata = elegir_plantilla_activa(
            await self.plantillas.listar_activas(),
            organizacion_id,
        )
        if candidata is None:
            raise PlantillaActivaInexistenteError()

        return PlantillaActivaDTO(
            plantilla_id=candidata.id,
            version=candidata.version,
            instruccion=candidata.instruccion,
            esquema=candidata.esquema,
        )


def elegir_plantilla_activa(
    candidatas: list[PlantillaExtraccion],
    organizacion_id: UUID,
) -> PlantillaExtraccion | None:
    """La plantilla activa de la organizacion, o `None` si no hay ninguna.

    La de la organizacion manda sobre la del sistema. Dentro de cada grupo
    gana la version mas alta: cuando hay mas de una activa, la mas nueva es
    la que el navegador esta usando.
    """
    propias = [
        candidata for candidata in candidatas if candidata.organizacion_id == organizacion_id
    ]
    del_sistema = [candidata for candidata in candidatas if candidata.organizacion_id is None]
    for grupo in (propias, del_sistema):
        if grupo:
            return max(grupo, key=lambda candidata: (candidata.version, str(candidata.id)))
    return None
