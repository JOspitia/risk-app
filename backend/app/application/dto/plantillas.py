"""DTOs de las plantillas de extraccion.

Los casos de uso **devuelven DTOs, no entidades**: el recurso HTTP decide que
campos salen, y el dominio no sabe nada de JSON (`SKILL.md` 1.5 y 1.8).

Cinco DTOs:

1. `CrearPlantillaCommand`: lo que el cliente pide crear.
2. `EditarPlantillaCommand`: lo que el cliente pide editar. **El nombre no
   viaja como parte del contrato**: editar no renombra, crea una version
   nueva (HU-11, S2).
3. `CambiarVersionPlantillaCommand`: que version se activa o se desactiva.
4. `PlantillaResourceDTO`: la plantilla, como la ve el cliente.
5. `PlantillaDetalleDTO`: la plantilla con su historial de versiones.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class CrearPlantillaCommand:
    """Lo que el cliente pide crear.

    La organizacion **no** viaja: sale del contexto del actor. Si el cliente
    manda otra, se ignora (CE-04).
    """

    nombre: str
    instruccion: str
    esquema: dict[str, Any]


@dataclass(frozen=True)
class EditarPlantillaCommand:
    """Lo que el cliente pide editar.

    `nombre` se acepta y **se ignora**: editar crea una version nueva del
    mismo nombre, no una plantilla con otro nombre (HU-11, S2).
    """

    instruccion: str
    esquema: dict[str, Any]
    nombre: str | None = None


@dataclass(frozen=True)
class CambiarVersionPlantillaCommand:
    """Que version de que plantilla se activa o se desactiva."""

    plantilla_id: UUID
    version: int
    activar: bool


@dataclass(frozen=True)
class PlantillaResourceDTO:
    """La plantilla, como la ve el cliente.

    `organizacion_id` nulo es la plantilla del sistema. `es_del_sistema` lo
    dice de forma explicita para que la interfaz distinga las dos sin
    tener que interpretar el nulo (EC-02).
    """

    plantilla_id: UUID
    nombre: str
    version: int
    activa: bool
    organizacion_id: UUID | None
    es_del_sistema: bool
    instruccion: str
    esquema: dict[str, Any]


@dataclass(frozen=True)
class OpcionFiltroPlantillaDTO:
    """Una version de plantilla para filtrar documentos analizados."""

    plantilla_id: UUID
    nombre: str
    version: int
    activa: bool
    es_del_sistema: bool
    analisis: int


@dataclass(frozen=True)
class PlantillaVersionDTO:
    """Una version del historial de una plantilla.

    `analisis` es cuantos analisis usaron **esta** version. Desactivar una
    version no borra los analisis: siguen consultables y muestran la version
    que usaron (CA-07, S11).
    """

    version: int
    activa: bool
    instruccion: str
    esquema: dict[str, Any]
    analisis: int
    creado_en: datetime | None


@dataclass(frozen=True)
class PlantillaDetalleDTO:
    """La plantilla con su historial de versiones, de la mas nueva a la mas vieja."""

    plantilla_id: UUID
    nombre: str
    version: int
    activa: bool
    organizacion_id: UUID | None
    es_del_sistema: bool
    versiones: list[PlantillaVersionDTO]
