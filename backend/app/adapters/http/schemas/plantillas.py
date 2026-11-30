"""Contratos HTTP de las plantillas de extraccion.

El Resource es **la frontera de seguridad**: decide que campos salen. De la
plantilla sale lo que el cliente necesita (el nombre, la version, si esta
activa, de que organizacion es, la instruccion y el esquema) y **no** sale
nada interno: ni el `eliminado_en`, ni el `creado_en` de la version que se
edita, ni las filas del historial de analisis.

**Lo que el cliente manda y el backend ignora.** `version` y `activa` no son
parte del cuerpo de la peticion: los asigna el servidor (CE-01, CE-02). El
`nombre` de la edicion se acepta y se ignora, porque editar no renombra:
crea una version nueva del mismo nombre (HU-11, S2).

**El `esquema` es un objeto JSON libre.** El backend lo valida contra el
subconjunto que admite el motor y responde 422 nombrando la construccion
que no se admite (SP-03).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.application.dto.plantillas import (
    CrearPlantillaCommand,
    EditarPlantillaCommand,
    OpcionFiltroPlantillaDTO,
    PlantillaDetalleDTO,
    PlantillaResourceDTO,
    PlantillaVersionDTO,
)
from app.application.use_cases.plantillas import PlantillaActivaDTO
from app.domain.services.validacion_esquema_plantilla import MAX_LONGITUD_INSTRUCCION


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


class PlantillaResource(BaseModel):
    """La plantilla, como la ve el cliente.

    `organizacion_id` nulo es la plantilla del sistema. `es_del_sistema` lo
    dice de forma explicita para que la interfaz no tenga que interpretar el
    nulo (EC-02).
    """

    model_config = ConfigDict(extra="forbid")

    plantilla_id: UUID = Field(description="Identificador de la version mostrada")
    nombre: str
    version: int = Field(description="Version de la plantilla")
    activa: bool = Field(description="True si esta version es la que esta en uso")
    organizacion_id: UUID | None = Field(
        description="Organizacion de la plantilla. Nulo es la del sistema"
    )
    es_del_sistema: bool
    instruccion: str
    esquema: dict[str, Any]

    @classmethod
    def desde_dto(cls, dto: PlantillaResourceDTO) -> PlantillaResource:
        return cls(
            plantilla_id=dto.plantilla_id,
            nombre=dto.nombre,
            version=dto.version,
            activa=dto.activa,
            organizacion_id=dto.organizacion_id,
            es_del_sistema=dto.es_del_sistema,
            instruccion=dto.instruccion,
            esquema=dto.esquema,
        )


class OpcionFiltroPlantillaResource(BaseModel):
    """Version de plantilla asociada a cero o mas analisis visibles."""

    model_config = ConfigDict(extra="forbid")

    plantilla_id: UUID
    nombre: str
    version: int
    activa: bool
    es_del_sistema: bool
    analisis: int = Field(description="Analisis visibles que usaron esta version")

    @classmethod
    def desde_dto(cls, dto: OpcionFiltroPlantillaDTO) -> OpcionFiltroPlantillaResource:
        return cls(
            plantilla_id=dto.plantilla_id,
            nombre=dto.nombre,
            version=dto.version,
            activa=dto.activa,
            es_del_sistema=dto.es_del_sistema,
            analisis=dto.analisis,
        )


class PlantillaVersionResource(BaseModel):
    """Una version del historial de una plantilla.

    `analisis` es cuantos analisis usaron esa version. Desactivar una
    version no borra los analisis: siguen consultables y muestran la version
    que usaron (CA-07, S11).
    """

    model_config = ConfigDict(extra="forbid")

    version: int
    activa: bool
    instruccion: str
    esquema: dict[str, Any]
    analisis: int = Field(description="Analisis que usaron esta version")
    creado_en: datetime | None = None

    @classmethod
    def desde_dto(cls, dto: PlantillaVersionDTO) -> PlantillaVersionResource:
        return cls(
            version=dto.version,
            activa=dto.activa,
            instruccion=dto.instruccion,
            esquema=dto.esquema,
            analisis=dto.analisis,
            creado_en=dto.creado_en,
        )


class PlantillaDetalleResource(BaseModel):
    """La plantilla con su historial de versiones, de la mas nueva a la mas vieja."""

    model_config = ConfigDict(extra="forbid")

    plantilla_id: UUID
    nombre: str
    version: int = Field(
        description="Version activa o, si no hay activa, la version mas reciente"
    )
    activa: bool
    organizacion_id: UUID | None
    es_del_sistema: bool
    versiones: list[PlantillaVersionResource]

    @classmethod
    def desde_dto(cls, dto: PlantillaDetalleDTO) -> PlantillaDetalleResource:
        return cls(
            plantilla_id=dto.plantilla_id,
            nombre=dto.nombre,
            version=dto.version,
            activa=dto.activa,
            organizacion_id=dto.organizacion_id,
            es_del_sistema=dto.es_del_sistema,
            versiones=[PlantillaVersionResource.desde_dto(version) for version in dto.versiones],
        )


class _PlantillaWriteRequest(BaseModel):
    """Base que descarta solo los campos de control asignados por servidor."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def ignorar_campos_controlados(cls, valores: Any) -> Any:
        """Ignora metadatos autoritativos sin aceptar errores tipograficos."""
        if not isinstance(valores, dict):
            return valores
        return {
            clave: valor
            for clave, valor in valores.items()
            if clave not in {"version", "activa", "organizacion_id"}
        }


class CrearPlantillaRequest(_PlantillaWriteRequest):
    """El cuerpo del alta de una plantilla.

    `version`, `activa` y `organizacion_id` se ignoran si el cliente los
    manda: los asigna el servidor o salen del contexto del actor (CE-01,
    CE-04).

    La `instruccion` tiene un tope grueso aqui y el fino en el dominio: el
    limite que aplica es `MAX_LONGITUD_INSTRUCCION` (4000), y el backend
    responde 422 con el codigo `instruccion_plantilla_invalida` (SP-05).
    """

    nombre: str = Field(min_length=1, max_length=120)
    instruccion: str = Field(
        min_length=1,
        max_length=20000,
        description=(
            "Instruccion de extraccion. El limite que aplica el backend es de "
            f"{MAX_LONGITUD_INSTRUCCION} caracteres"
        ),
    )
    esquema: dict[str, Any] = Field(
        description="JSON Schema de los campos que se le piden al modelo"
    )

    def a_command(self) -> CrearPlantillaCommand:
        """La peticion al comando del caso de uso."""
        return CrearPlantillaCommand(
            nombre=self.nombre,
            instruccion=self.instruccion,
            esquema=self.esquema,
        )


class EditarPlantillaRequest(_PlantillaWriteRequest):
    """El cuerpo de la edicion de una plantilla.

    `nombre` se acepta y **se ignora**: editar crea una version nueva del
    mismo nombre, no una plantilla con otro nombre (HU-11, S2).
    """

    nombre: str | None = Field(
        default=None,
        max_length=120,
        description="Se recibe y se IGNORA: la edicion no cambia el nombre",
    )
    instruccion: str = Field(
        min_length=1,
        max_length=20000,
        description=(
            "Instruccion de extraccion. El limite que aplica el backend es de "
            f"{MAX_LONGITUD_INSTRUCCION} caracteres"
        ),
    )
    esquema: dict[str, Any] = Field(
        description="JSON Schema de los campos que se le piden al modelo"
    )

    def a_command(self) -> EditarPlantillaCommand:
        """La peticion al comando del caso de uso."""
        return EditarPlantillaCommand(
            instruccion=self.instruccion,
            esquema=self.esquema,
            nombre=self.nombre,
        )
