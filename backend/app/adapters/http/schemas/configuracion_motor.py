"""Recursos y peticiones de la configuracion del motor IA.

El Resource es **la frontera de seguridad**: decide que campos salen. La
configuracion no tiene datos sensibles, pero si tiene un campo que el
cliente **no** puede escribir: el tamano de bloque.

**El tamano de bloque se recibe y se ignora.** El cliente lo puede mandar
(una pantalla que lo muestre tiene que poder enviarlo), pero lo que se
guarda es el **derivado** de la ventana de contexto del modelo (CA-02,
CE-01). Por eso el campo existe en la peticion y no se usa: no es un error
tirado, es la decision de que el valor unico sale de la formula.

`extra = "forbid"` es una decision consciente del proyecto (`SKILL.md` 1.3):
un cliente que manda una clave desconocida recibe 422 en vez de un 400
silencioso.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.application.dto.configuracion_motor import (
    ConfiguracionMotorDTO,
    GuardarConfiguracionMotorCommand,
    ModeloMotorDTO,
)


class ConfiguracionMotorResource(BaseModel):
    """La configuracion efectiva del motor, con su origen.

    `origen_modelo` dice de donde sale cada valor: `usuario`, `organizacion`
    o `default` (CA-01, SP-07).
    """

    modelo: str = Field(description="Modelo del motor que se esta usando")
    origen_modelo: str = Field(
        description="De donde sale el modelo: usuario | organizacion | default"
    )
    modo_ejecucion: str = Field(description="Donde corre el motor. En la v1, solo el navegador")
    ventana_contexto: int = Field(description="Tokens de contexto que se le piden al modelo")
    tamano_chunk_paginas: int = Field(description="Paginas por bloque. Derivado, no editable")
    tamano_chunk_paginas_calculado: bool = Field(
        description="True cuando el tamano de bloque es un valor derivado",
    )
    overlap_paginas: int = Field(description="Paginas de solapamiento entre bloques")
    temperatura: float = Field(description="Temperatura de la generacion")
    modelo_disponible: bool = Field(
        description="False cuando el modelo guardado ya no esta en el catalogo (SP-08)",
    )
    modelo_sugerido: str = Field(description="Modelo que sugiere el sistema")
    puede_usar_sugerido: bool = Field(
        description="True cuando el modelo sugerido sigue disponible en el catalogo",
    )

    @classmethod
    def from_model(cls, dto: ConfiguracionMotorDTO) -> ConfiguracionMotorResource:
        return cls(
            modelo=dto.modelo,
            origen_modelo=dto.origen_modelo,
            modo_ejecucion=dto.modo_ejecucion,
            ventana_contexto=dto.ventana_contexto,
            tamano_chunk_paginas=dto.tamano_chunk_paginas,
            tamano_chunk_paginas_calculado=dto.tamano_chunk_paginas_calculado,
            overlap_paginas=dto.overlap_paginas,
            temperatura=dto.temperatura,
            modelo_disponible=dto.modelo_disponible,
            modelo_sugerido=dto.modelo_sugerido,
            puede_usar_sugerido=dto.puede_usar_sugerido,
        )


class ModeloMotorResource(BaseModel):
    """Un modelo del catalogo, con lo que el navegador necesita para decidir."""

    clave: str = Field(description="Identificador del modelo en WebLLM")
    nombre: str
    ventana_contexto: int = Field(description="Tokens de contexto del modelo")
    vram_estimada_mb: int = Field(description="Memoria de video estimada, en megabytes")
    requiere_shader_f16: bool
    modo_thinking: bool = Field(
        description="True si el modelo genera tokens de razonamiento (familia Qwen3)",
    )
    recomendado_extraccion: bool
    nota: str | None = None
    proveedor: str = "webllm"
    estado: str = "activo"

    @classmethod
    def from_model(cls, dto: ModeloMotorDTO) -> ModeloMotorResource:
        return cls(
            clave=dto.clave,
            nombre=dto.nombre,
            ventana_contexto=dto.ventana_contexto,
            vram_estimada_mb=dto.vram_estimada_mb,
            requiere_shader_f16=dto.requiere_shader_f16,
            modo_thinking=dto.modo_thinking,
            recomendado_extraccion=dto.recomendado_extraccion,
            nota=dto.nota,
            proveedor=dto.proveedor,
            estado=dto.estado,
        )


class GuardarConfiguracionMotorRequest(BaseModel):
    """Guardar la configuracion del motor.

    `ambito` decide si se guarda la preferencia personal o la politica de la
    organizacion. **El permiso decide si puede**: el cliente pide un ambito
    y el backend lo concede o lo niega (CE-04, SP-01).

    `ventana_contexto`, `temperatura` y `overlap_paginas` se validan en el
    dominio, no aqui: asi el error lleva el codigo que la pantalla distingue
    (`ventana_de_contexto_invalida`, `temperatura_fuera_de_rango`,
    `solapamiento_invalido`) y no el codigo generico de la validacion de
    forma.
    """

    ambito: Literal["usuario", "organizacion"] = Field(
        default="usuario",
        description="Ambito de la configuracion que se guarda",
    )
    modelo: str = Field(min_length=1, max_length=120)
    modo_ejecucion: str = Field(
        default="navegador_local",
        max_length=40,
        description="Solo 'navegador_local' existe en la v1 (CA-11)",
    )
    ventana_contexto: int | None = Field(
        default=None,
        ge=1,
        description="Tokens de contexto. Si no viene, se usa la del modelo",
    )
    overlap_paginas: int = Field(
        default=1,
        description="Paginas de solapamiento. Tiene que ser menor que el bloque derivado",
    )
    temperatura: float = Field(
        default=0.10,
        description="Temperatura de la generacion, entre 0 y el tope configurado",
    )
    tamano_chunk_paginas: int | None = Field(
        default=None,
        ge=1,
        description=(
            "Se recibe y se IGNORA: el tamano de bloque es derivado de la ventana "
            "de contexto del modelo (CA-02, CE-01)"
        ),
    )

    model_config = {"extra": "forbid"}

    def a_command(self) -> GuardarConfiguracionMotorCommand:
        """La peticion al comando del caso de uso."""
        return GuardarConfiguracionMotorCommand(
            ambito=self.ambito,
            modelo=self.modelo,
            modo_ejecucion=self.modo_ejecucion,
            ventana_contexto=self.ventana_contexto,
            overlap_paginas=self.overlap_paginas,
            temperatura=self.temperatura,
            tamano_chunk_paginas=self.tamano_chunk_paginas,
        )
