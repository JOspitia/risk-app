"""Catalogo de modelos del navegador: la lista cerrada que valida el backend.

El catalogo **vive en el backend** y no en el navegador por dos razones:

1. El backend es quien valida el modelo al guardar (SP-02: un modelo que no
   existe es 422) y quien **calcula el tamano de bloque**: la aritmetica
   necesita la ventana de contexto del modelo, y la ventana de contexto esta
   aqui.
2. El navegador **lo pide y lo muestra**: el equipo puede correr una lista de
   modelos, y esa lista se cruza con la capacidad detectada en el navegador
   (WebGPU). El navegador sugiere; el backend valida.

La fuente de los datos es `docs/CONTEXTO.md` seccion 5.4. No son dos listas:
un modelo que aparece en una aparece en las dos.

**Un modelo que sale del catalogo deja de ser guardable, pero no deja de ser
leible** (SP-08). Por eso el catalogo no es solo una lista de permitidos: es
la fuente de la verdad sobre el estado de cada modelo. La fila guardada de
alguien que usaba un modelo retirado se sigue leyendo, y se marca
`no_disponible`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class ModeloMotor:
    """Un modelo del navegador, con lo que hace falta para decidir sobre el."""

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


# La ventana de contexto de los modelos precompilados de WebLLM: 4096 tokens.
VENTANA_DE_CONTEXTO_MODELOS = 4096

# El catalogo, ordenado de menor a mayor VRAM. La fuente es
# `docs/CONTEXTO.md` seccion 5.4 (verificada el 2026-11-27).
CATALOGO_MODELOS: tuple[ModeloMotor, ...] = (
    ModeloMotor(
        clave="gemma3-1b-it-q4f16_1-MLC",
        nombre="Gemma 3 1B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=711,
        requiere_shader_f16=False,
        modo_thinking=False,
        recomendado_extraccion=False,
        nota="La mas ligera con capacidad util",
    ),
    ModeloMotor(
        clave="Llama-3.2-1B-Instruct-q4f16_1-MLC",
        nombre="Llama 3.2 1B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=879,
        requiere_shader_f16=False,
        modo_thinking=False,
        recomendado_extraccion=False,
        nota="Equipos con muy poca VRAM",
    ),
    ModeloMotor(
        clave="Qwen3-0.6B-q4f16_1-MLC",
        nombre="Qwen3 0.6B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=1400,
        requiere_shader_f16=False,
        modo_thinking=True,
        recomendado_extraccion=False,
        nota="Modo thinking: genera tokens extra, no recomendado para extraccion estricta",
    ),
    ModeloMotor(
        clave="Qwen3.5-0.8B-q4f16_1-MLC",
        nombre="Qwen3.5 0.8B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=1600,
        requiere_shader_f16=False,
        modo_thinking=True,
        recomendado_extraccion=False,
        nota="Modo thinking: genera tokens extra, no recomendado para extraccion estricta",
    ),
    ModeloMotor(
        clave="gemma-2-2b-it-q4f16_1-MLC",
        nombre="Gemma 2 2B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=1900,
        requiere_shader_f16=False,
        modo_thinking=False,
        recomendado_extraccion=False,
    ),
    ModeloMotor(
        clave="Qwen3-1.7B-q4f16_1-MLC",
        nombre="Qwen3 1.7B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=2000,
        requiere_shader_f16=False,
        modo_thinking=True,
        recomendado_extraccion=False,
        nota="Modo thinking: no recomendado para extraccion",
    ),
    ModeloMotor(
        clave="Llama-3.2-3B-Instruct-q4f16_1-MLC",
        nombre="Llama 3.2 3B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=2200,
        requiere_shader_f16=False,
        modo_thinking=False,
        recomendado_extraccion=True,
        nota="Buen equilibrio capacidad / VRAM",
    ),
    ModeloMotor(
        clave="gemma-4-E2B-it-q4f16_1-MLC",
        nombre="Gemma 4 E2B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=3300,
        requiere_shader_f16=True,
        modo_thinking=False,
        recomendado_extraccion=False,
        nota="Requiere shader-f16",
    ),
    ModeloMotor(
        clave="Phi-4-mini-instruct-q4f16_1-MLC",
        nombre="Phi-4 mini",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=3400,
        requiere_shader_f16=False,
        modo_thinking=False,
        recomendado_extraccion=True,
        nota="Fuerte en extraccion estructurada",
    ),
    ModeloMotor(
        clave="Qwen3-4B-q4f16_1-MLC",
        nombre="Qwen3 4B",
        ventana_contexto=VENTANA_DE_CONTEXTO_MODELOS,
        vram_estimada_mb=3400,
        requiere_shader_f16=False,
        modo_thinking=True,
        recomendado_extraccion=False,
        nota="Modo thinking: penaliza latencia",
    ),
    ModeloMotor(
        clave="deepseek-chat",
        nombre="DeepSeek Chat (cloud test)",
        ventana_contexto=65536,
        vram_estimada_mb=0,
        requiere_shader_f16=False,
        modo_thinking=False,
        recomendado_extraccion=False,
        nota="Cloud provider: document text is sent to DeepSeek. For local testing only.",
        proveedor="deepseek",
    ),
)

# El modelo por defecto del sistema: el mas fuerte para extraccion
# estructurada. Es el que se aplica cuando nadie ha guardado nada (SP-07).
MODELO_POR_DEFECTO = "Phi-4-mini-instruct-q4f16_1-MLC"

# El modelo que el sistema sugiere: el mejor equilibrio entre capacidad y
# VRAM. Es el que cabe en mas equipos, y el que el navegador propone cuando
# detecta la capacidad del equipo (CA-06).
MODELO_SUGERIDO = "Llama-3.2-3B-Instruct-q4f16_1-MLC"


def buscar_modelo(clave: str) -> ModeloMotor | None:
    """El modelo con esa clave, o `None` si no esta en el catalogo.

    `None` significa dos cosas distintas, y la diferencia importa:

    - **Nunca existio** (o el cliente mando cualquier cosa): el guardado es
      422 (SP-02).
    - **Existio y se retiro**: el guardado tambien es 422 (SP-08), pero la
      configuracion que ya esta guardada **se sigue leyendo** y se marca
      `no_disponible`.

    El backend no puede distinguir una cosa de la otra, y no lo necesita: en
    los dos casos el modelo no se puede guardar.
    """
    for modelo in CATALOGO_MODELOS:
        if modelo.clave == clave:
            return modelo
    return None


def modelos_del_catalogo(
    claves_permitidas: Sequence[str] | None = None,
) -> tuple[ModeloMotor, ...]:
    """El catalogo vigente.

    `claves_permitidas` es el recorte de `MODELOS_DISPONIBLES`: la variable de
    entorno que acota el catalogo en equipos restringidos. `None` significa
    "sin recorte": todos los modelos del catalogo.
    """
    activos = tuple(modelo for modelo in CATALOGO_MODELOS if modelo.estado == "activo")
    if claves_permitidas is None:
        return activos
    permitidas = frozenset(claves_permitidas)
    return tuple(modelo for modelo in activos if modelo.clave in permitidas)
