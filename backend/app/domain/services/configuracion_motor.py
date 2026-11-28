"""Reglas puras de la configuracion del motor: el calculo y las validaciones.

Son funciones puras: sin base de datos, sin red, sin framework. Viven en el
dominio porque son **reglas del negocio**, no un detalle de la base ni de la
API, y por eso se prueban solas (`SKILL.md` 13.8).

La regla central es la de `SKILL.md` 10.2.3: **el tamano de bloque se deriva
de la ventana de contexto del modelo**, no se escribe a mano. Un bloque de 10
paginas en un modelo de 4K no cabe, y el sintoma no es "el bloque es
grande": es que el modelo devuelve basura (CE-01).
"""

from __future__ import annotations

from app.domain.entities.modelo_motor import ModeloMotor
from app.domain.errors import (
    ModeloDesconocidoError,
    SolapamientoInvalidoError,
    TemperaturaFueraDeRangoError,
    VentanaDeContextoInvalidaError,
)

# Los tokens que se reservan para la instruccion, el esquema JSON y la salida
# esperada. Es la estimacion de `docs/CONTEXTO.md` seccion 5.5.
TOKENS_RESERVADOS = 1200

# Los tokens que se estiman por pagina. Es una **estimacion** dentro del
# rango 600-900: se calibra con documentos reales (suposicion 3 de la HU-04,
# `[PENDIENTE]` medir con el PDF de referencia).
TOKENS_POR_PAGINA = 900

# La ventana de contexto no baja de 2048 tokens: por debajo no cabe ni la
# instruccion con su esquema (parametros editables de la HU-04).
MINIMO_VENTANA_CONTEXTO = 2048

# La temperatura baja es la del analisis de riesgos: el modelo extrae, no
# inventa (suposicion 5 de la HU-04).
MINIMO_TEMPERATURA = 0.0


def calcular_paginas_por_bloque(
    ventana_contexto: int,
    tokens_reservados: int,
    tokens_por_pagina: int,
) -> int:
    """Las paginas por bloque que caben en una ventana de contexto.

    Con 4096 de ventana, 1200 reservados y 900 tokens por pagina: **3
    paginas por bloque**. Ese es el valor por defecto del sistema.

    **Esta funcion no recibe `overlap_paginas`, y no es un olvido.** El
    solapamiento no cambia cuantas paginas caben en la ventana: cambia
    **cuanto se avanza** entre bloque y bloque (`SKILL.md` 10.2.3).
    """
    utiles = ventana_contexto - tokens_reservados
    if utiles <= 0:
        raise VentanaDeContextoInvalidaError(
            f"La ventana de {ventana_contexto} tokens no alcanza para la "
            f"instruccion y la salida ({tokens_reservados} tokens reservados)"
        )
    return max(1, utiles // tokens_por_pagina)


def validar_modelo(clave: str, catalogo: tuple[ModeloMotor, ...]) -> ModeloMotor:
    """El modelo del catalogo, o 422 si no esta (SP-02 y SP-08).

    El modelo se valida contra una **lista cerrada**: no se interpola en
    ninguna consulta ni en ningun nombre de archivo (CE-03).
    """
    for modelo in catalogo:
        if modelo.clave == clave:
            return modelo
    raise ModeloDesconocidoError(clave=clave)


def validar_temperatura(temperatura: float, maximo: float) -> float:
    """La temperatura, si esta dentro del rango (SP-04).

    El tope lo fija `MAX_TEMPERATURA`; el piso es 0.0 porque la temperatura
    mas conservadora es la que extrae sin inventar (EC-03).
    """
    if temperatura < MINIMO_TEMPERATURA or temperatura > maximo:
        raise TemperaturaFueraDeRangoError(
            f"La temperatura debe estar entre {MINIMO_TEMPERATURA} y {maximo}"
        )
    return temperatura


def validar_ventana_contexto(ventana: int, modelo: ModeloMotor) -> int:
    """La ventana de contexto, si es compatible con el modelo (SP-06).

    La ventana **pertenece al modelo**: no se puede pedirle a un modelo de 4K
    una ventana de 200.000 tokens. El minimo es 2048 (EC-02).
    """
    if ventana < MINIMO_VENTANA_CONTEXTO or ventana > modelo.ventana_contexto:
        raise VentanaDeContextoInvalidaError(
            f"La ventana de contexto debe estar entre {MINIMO_VENTANA_CONTEXTO} "
            f"y {modelo.ventana_contexto} tokens, que es la del modelo "
            f"'{modelo.clave}'"
        )
    return ventana


def validar_solapamiento(overlap: int, tamano_chunk: int) -> int:
    """El solapamiento, si puede dividirse el documento (SP-05).

    El solapamiento tiene que ser **menor** que el tamano de bloque: con un
    solapamiento igual o mayor, el troceador no avanza y el chunking falla en
    tiempo de ejecucion. Cero si esta permitido (EC-02).
    """
    if overlap < 0 or overlap >= tamano_chunk:
        raise SolapamientoInvalidoError(
            f"El solapamiento debe estar entre 0 y {tamano_chunk - 1} paginas, "
            f"segun el tamano de bloque derivado"
        )
    return overlap
