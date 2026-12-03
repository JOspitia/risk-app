"""DTOs for extraction templates.

Use cases **return DTOs, not entities**: the HTTP resource decides which
fields are exposed, and the domain knows nothing about JSON (`SKILL.md` 1.5
and 1.8).

Cinco DTOs:

1. `CrearPlantillaCommand`: template creation requested by the client.
2. `EditarPlantillaCommand`: template edit requested by the client. **The
   name is not part of the contract**: editing creates a new version; it does
   not rename the template (HU-11, S2).
3. `CambiarVersionPlantillaCommand`: the version to activate or deactivate.
4. `PlantillaResourceDTO`: the template as seen by the client.
5. `PlantillaDetalleDTO`: the template and its version history.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class CrearPlantillaCommand:
    """Template data requested by the client for creation.

    The organization is **not** sent: it comes from the actor's context. Any
    organization supplied by the client is ignored (CE-04).
    """

    name: str
    instruccion: str
    esquema: dict[str, Any]


@dataclass(frozen=True)
class EditarPlantillaCommand:
    """Template data requested by the client for editing.

    `nombre` is accepted and **ignored**: editing creates a new version of
    the same template, not a template with a different name (HU-11, S2).
    """

    instruccion: str
    esquema: dict[str, Any]
    name: str | None = None


@dataclass(frozen=True)
class CambiarVersionPlantillaCommand:
    """Which version of which template to activate or deactivate."""

    plantilla_id: UUID
    version: int
    activar: bool


@dataclass(frozen=True)
class PlantillaResourceDTO:
    """A template as seen by the client.

    A null `organizacion_id` identifies a system template. `es_del_sistema`
    states this explicitly so the interface can distinguish the two without
    interpreting the null value (EC-02).
    """

    plantilla_id: UUID
    name: str
    version: int
    active: bool
    organization_id: UUID | None
    es_del_sistema: bool
    instruccion: str
    esquema: dict[str, Any]


@dataclass(frozen=True)
class OpcionFiltroPlantillaDTO:
    """A template version used to filter analyzed documents."""

    plantilla_id: UUID
    name: str
    version: int
    active: bool
    es_del_sistema: bool
    analysis: int


@dataclass(frozen=True)
class PlantillaVersionDTO:
    """A version in a template's history.

    `analisis` is the number of analyses that used **this** version.
    Deactivating a version does not delete analyses: they remain queryable and
    show which version they used (CA-07, S11).
    """

    version: int
    active: bool
    instruccion: str
    esquema: dict[str, Any]
    analysis: int
    creado_en: datetime | None


@dataclass(frozen=True)
class PlantillaDetalleDTO:
    """A template and its version history, from newest to oldest."""

    plantilla_id: UUID
    name: str
    version: int
    active: bool
    organization_id: UUID | None
    es_del_sistema: bool
    versiones: list[PlantillaVersionDTO]
