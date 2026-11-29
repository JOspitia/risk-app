"""Contratos HTTP del seguimiento de trabajos."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ActividadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id_reporte: str = Field(min_length=1, max_length=100)
    tipo: Literal["extraccion", "bloque", "reduce", "persistencia"]
    mensaje: str = Field(default="", max_length=240)
    pagina_inicio: int | None = Field(default=None, ge=1)
    pagina_fin: int | None = Field(default=None, ge=1)
    duracion_ms: int | None = Field(default=None, ge=0, le=2_147_483_647)

    @field_validator("mensaje")
    @classmethod
    def mensaje_sin_contenido_documental(cls, mensaje: str) -> str:
        """Solo permite mensajes de estado conocidos; nunca texto libre del PDF."""
        permitidos = (
            r"Análisis en cola\.",
            r"Texto extraído localmente\.",
            r"Bloque \d+ de \d+ completado\.",
            r"Consolidación \d+ de \d+\.",
            r"El análisis terminó con error\.",
        )
        if mensaje and not any(re.fullmatch(patron, mensaje) for patron in permitidos):
            raise ValueError("La actividad debe ser un mensaje de estado, no texto libre")
        return mensaje


class ReportarTrabajoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    estado: Literal["en_proceso", "error", "cancelado"] = "en_proceso"
    progreso: int = Field(ge=0, le=100)
    paso_actual: str | None = Field(default=None, max_length=160)
    error_mensaje: str | None = Field(default=None, max_length=500)
    actividades: list[ActividadRequest] = Field(default_factory=list, max_length=50)

    @field_validator("paso_actual")
    @classmethod
    def paso_sin_contenido_documental(cls, paso: str | None) -> str | None:
        """Restringe el paso a etiquetas de etapa y avance, no a extractos del PDF."""
        if paso is None:
            return None
        permitidos = (
            r"Trabajo iniciado",
            r"Extrayendo texto",
            r"Análisis detenido",
            r"Bloque \d+ de \d+ analizado\. Paginas \d+-\d+\.",
            r"Consolidando los resumenes parciales: \d+ de \d+\.",
        )
        if not any(re.fullmatch(patron, paso) for patron in permitidos):
            raise ValueError("El paso debe ser una etiqueta de progreso segura")
        return paso

    @field_validator("error_mensaje")
    @classmethod
    def error_generico(cls, mensaje: str | None) -> str | None:
        if mensaje not in (None, "El análisis falló en el navegador."):
            raise ValueError("El error del trabajo debe ser genérico")
        return mensaje

    def a_dict(self) -> dict[str, object]:
        return self.model_dump(mode="json")


class AbrirTrabajoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    documento_id: UUID


class ActividadResource(BaseModel):
    id_reporte: str
    tipo: str
    mensaje: str | None
    pagina_inicio: int | None
    pagina_fin: int | None
    duracion_ms: int | None
    creado_en: datetime


class TrabajoResource(BaseModel):
    id: UUID
    documento_id: UUID
    estado: str
    progreso: int
    paso_actual: str | None
    modo: str
    iniciado_en: datetime | None
    finalizado_en: datetime | None
    duracion_ms: int | None
    error_mensaje: str | None
    creado_en: datetime
    actividades: list[ActividadResource] = Field(default_factory=list)
    reintentos_reanudacion: int = 0

    @classmethod
    def desde_fila(cls, fila: dict[str, object]) -> TrabajoResource:
        return cls.model_validate(fila)
