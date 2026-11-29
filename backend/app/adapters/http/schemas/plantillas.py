"""Contratos HTTP de la plantilla de extraccion."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.application.use_cases.plantillas import PlantillaActivaDTO


class PlantillaActivaResource(BaseModel):
    """La plantilla que el navegador usa para armar el prompt y el esquema.

    Es la frontera de seguridad de la API: de la plantilla sale solo lo que
    el cliente necesita, ni el `organizacion_id` ni la `nombre` interno.
    """

    model_config = ConfigDict(extra="forbid")

    plantilla_id: UUID
    version: int
    instruccion: str
    esquema: dict[str, Any]

    @classmethod
    def desde_dto(cls, dto: PlantillaActivaDTO) -> PlantillaActivaResource:
        return cls(
            plantilla_id=dto.plantilla_id,
            version=dto.version,
            instruccion=dto.instruccion,
            esquema=dto.esquema,
        )
