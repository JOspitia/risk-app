"""DTOs de la configuracion del motor IA.

Los casos de uso **devuelven DTOs, no entidades**: el recurso HTTP decide que
campos salen, y el dominio no sabe nada de JSON (`SKILL.md` 1.5 y 1.8).

Tres DTOs:

1. `ConfiguracionMotorDTO`: la configuracion **efectiva**, con el origen de
   cada valor (CA-01).
2. `ModeloMotorDTO`: un modelo del catalogo, con lo que el navegador necesita
   para decidir si el equipo lo puede correr.
3. `GuardarConfiguracionMotorCommand`: lo que el cliente pide guardar.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModeloMotorDTO:
    """Un modelo del catalogo, como lo ve el navegador."""

    clave: str
    nombre: str
    ventana_contexto: int
    vram_estimada_mb: int
    requiere_shader_f16: bool
    modo_thinking: bool
    recomendado_extraccion: bool
    nota: str | None = None
    proveedor: str = "webllm"
    estado: str = "activo"


@dataclass(frozen=True)
class ConfiguracionMotorDTO:
    """La configuracion efectiva del motor.

    `origen_modelo` dice de donde sale: `usuario`, `organizacion` o `default`
    (CA-01, SP-07). `modelo_disponible` es False cuando el modelo guardado ya
    no esta en el catalogo: la configuracion **sigue siendo valida para
    leer**, pero no se puede volver a guardar (SP-08).
    """

    modelo: str
    origen_modelo: str
    modo_ejecucion: str
    ventana_contexto: int
    tamano_chunk_paginas: int
    tamano_chunk_paginas_calculado: bool
    overlap_paginas: int
    temperatura: float
    modelo_disponible: bool
    modelo_sugerido: str
    puede_usar_sugerido: bool


@dataclass(frozen=True)
class GuardarConfiguracionMotorCommand:
    """Lo que el cliente pide guardar.

    `ambito` decide si se guarda la preferencia personal o la politica de la
    organizacion. El permiso decide si puede: el ambito lo pide el cliente,
    lo concede el permiso (CE-04).

    `tamano_chunk_paginas` lo puede mandar el cliente, pero **se ignora**:
    el valor guardado es el derivado de la ventana de contexto (CA-02, CE-01).
    """

    ambito: str
    modelo: str
    modo_ejecucion: str
    ventana_contexto: int | None
    overlap_paginas: int
    temperatura: float
    tamano_chunk_paginas: int | None = None
