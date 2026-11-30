"""Documento privado registrado para analisis."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID


@dataclass(frozen=True)
class Documento:
    """Metadatos persistidos; el contenido PDF nunca forma parte del dominio."""

    id: UUID
    usuario_id: UUID
    organizacion_id: UUID | None
    nombre_archivo: str
    hash_sha256: str
    total_paginas: int
    tamano_bytes: int
    ruta_archivo: str | None = None
    tipo_mime: str = "application/pdf"
    archivado_en: datetime | None = None
    estado: str = "en_proceso"
    error_mensaje: str | None = None
    creado_en: datetime | None = None
    actualizado_en: datetime | None = None
    servicio: str | None = None
    version_servicio: str | None = None
    nombre_evaluacion: str | None = None
    owner_defecto_nombre: str | None = None
    owner_defecto_email: str | None = None
    fecha_reporte: date | None = None
    fecha_vencimiento: date | None = None
    pentest_origen_id: UUID | None = None
