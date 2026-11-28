"""Entidad de dominio de la configuracion del motor IA.

Es la fila de `configuracion_motor`: la parametrizacion que usa el motor para
analizar un documento. Vive en `domain/` porque es un concepto del negocio, no
un detalle de la tabla.

**El ambito es parte de la fila, no un dato de la peticion.** Hay exactamente
una fila por persona y una por organizacion, y la precedencia es
`usuario > organizacion > default` (CA-04). La organizacion la decide el
permiso, no el cuerpo de la peticion (CE-04).

El `modo_ejecucion` es un enum, no un texto libre: en la v1 solo existe
`navegador_local` (ADR-06 y ADR-19). `servidor_python` no describe nada real
y se rechaza con 422 (CA-11, CE-08).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class AmbitoConfiguracion(StrEnum):
    """A quien aplica la configuracion.

    `usuario` es la preferencia personal; `organizacion` es la politica del
    equipo, y la edita quien tenga `configuracion.editar` (suposicion 7 de la
    HU-04).
    """

    USUARIO = "usuario"
    ORGANIZACION = "organizacion"


class ModoEjecucion(StrEnum):
    """Donde corre el motor.

    En la v1 el motor corre en el navegador del usuario: no hay servidor de
    modelos (ADR-06, ADR-19, DP-11).
    """

    NAVEGADOR_LOCAL = "navegador_local"


class OrigenConfiguracion(StrEnum):
    """De donde sale el valor efectivo.

    `default` es la ausencia de configuracion guardada: se devuelven los
    valores por defecto del sistema (SP-07).
    """

    USUARIO = "usuario"
    ORGANIZACION = "organizacion"
    DEFAULT = "default"


@dataclass(frozen=True)
class ConfiguracionMotor:
    """Una fila de `configuracion_motor`.

    `tamano_chunk_paginas` es el valor **derivado** de la ventana de contexto
    del modelo: nunca es lo que el cliente pidio (CA-02, CE-01).
    """

    usuario_id: UUID | None
    organizacion_id: UUID | None
    ambito: AmbitoConfiguracion
    modelo: str
    modo_ejecucion: ModoEjecucion
    tamano_chunk_paginas: int
    overlap_paginas: int
    ventana_contexto: int
    temperatura: float
