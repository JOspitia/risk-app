"""Domain entity for AI engine configuration.

This represents a row in `configuracion_motor`: the parameters used by the
engine to analyze a document. It belongs in `domain/` because it is a business
concept, not a table detail.

**The scope is part of the row, not request data.** There is exactly one row
per user and one per organization, with precedence
`usuario > organizacion > default` (CA-04). The permission determines the
organization, not the request body (CE-04).

`modo_ejecucion` is an enum, not free text: only `navegador_local` exists in
v1 (ADR-06 and ADR-19). `servidor_python` does not describe a real mode and
is rejected with 422 (CA-11, CE-08).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class AmbitoConfiguracion(StrEnum):
    """Who the configuration applies to.

    `usuario` is the personal preference; `organizacion` is the team policy,
    editable by anyone with `configuracion.editar` (HU-04 assumption 7).
    """

    USUARIO = "usuario"
    ORGANIZACION = "organizacion"


class ModoEjecucion(StrEnum):
    """Where the engine runs.

    In v1, the engine runs in the user's browser: there is no model server
    (ADR-06, ADR-19, DP-11).
    """

    NAVEGADOR_LOCAL = "navegador_local"


class OrigenConfiguracion(StrEnum):
    """Source of the effective value.

    `default` means no saved configuration exists: the system's default
    values are returned (SP-07).
    """

    USUARIO = "usuario"
    ORGANIZACION = "organizacion"
    DEFAULT = "default"


@dataclass(frozen=True)
class ConfiguracionMotor:
    """A row in `configuracion_motor`.

    `tamano_chunk_paginas` is **derived** from the model's context window; it
    is never the value requested by the client (CA-02, CE-01).
    """

    user_id: UUID | None
    organization_id: UUID | None
    scope: AmbitoConfiguracion
    modelo: str
    modo_ejecucion: ModoEjecucion
    tamano_chunk_paginas: int
    overlap_paginas: int
    ventana_contexto: int
    temperatura: float
