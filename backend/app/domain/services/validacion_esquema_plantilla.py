"""Validacion del **esquema** de una plantilla contra el subconjunto del motor.

Ojo con lo que se valida aqui: no es un resultado, es el **esquema** que la
plantilla declara. `app.domain.services.validacion_analisis` mide un valor
contra un esquema; este modulo mide el esquema contra lo que el motor
entiende.

**El motor no es un interprete de JSON Schema completo.** La generacion
restringida usa XGrammar, que soporta un subconjunto acotado (`SKILL.md`
10.3). Una plantilla que use `oneOf` no es un fallo de ejecucion posterior: es
una plantilla que **no se puede guardar**, y el backend lo dice al guardarla
(SP-03), no cuando el modelo ya fallo.

**El subconjunto admitido** es el de `SKILL.md` 10.3:

| Se admite | Se evita |
|---|---|
| `type` (texto o lista de textos) | `oneOf`, `anyOf`, `allOf`, `not` |
| `properties`, `required` | `patternProperties`, `dependentSchemas` |
| `items`, `enum` | `if` / `then` / `else` |
| `additionalProperties: false` | cualquier otra clave |
| `description` | |

El rechazo **nombra la construccion** y **donde esta**: "la construccion
`oneOf` no es soportada, en `properties.monto`". Un 422 que solo dice
"invalido" no dice que corregir.

**El recorrido es en profundidad.** Las construcciones prohibidas se detectan
tambien dentro de `properties`, de `items` y de los `properties` anidados: un
`oneOf` escondido en un campo de un objeto es igual de incompatible con el
motor.

**Este modulo es puro**: no importa nada del exterior, no lee la base y no
conoce el motor. Solo aplica las reglas.
"""

from __future__ import annotations

from typing import Any

from app.domain.errors import (
    EsquemaAnalisisInvalidoError,
    EsquemaPlantillaInvalidoError,
    InstruccionPlantillaInvalidaError,
)
from app.domain.services.validacion_analisis import validar_json_esquema

# Los tipos que admite el motor. **No es una copia**: el criterio vive en
# `validacion_analisis`, que es el que mide el resultado del analisis contra
# el mismo esquema. Este modulo lo consulta (ver `_tipo_admitido`), asi que
# los dos no pueden separarse.
#
# El valor de ejemplo de cada tipo es lo que se le pasa al validador para
# preguntar "¿este tipo lo entiende?". Un tipo que el validador rechaza es un
# tipo que el motor no admite.
VALOR_DE_EJEMPLO: dict[str, Any] = {
    "object": {},
    "array": [],
    "string": "",
    "integer": 0,
    "number": 0.0,
    "boolean": False,
    "null": None,
}

# Las claves que el motor interpreta. Cualquier otra no se interpretaria en
# silencio: mejor un 422 que diga cual es.
CLAVES_ADMITIDAS = frozenset(
    {
        "type",
        "properties",
        "required",
        "items",
        "enum",
        "additionalProperties",
        "description",
    }
)

# Las construcciones que el motor **no** interpreta. Se nombran una por una
# en el rechazo: son las que la HU prohibe (SP-03).
CONSTRUCCIONES_PROHIBIDAS = frozenset(
    {
        "oneOf",
        "anyOf",
        "allOf",
        "not",
        "patternProperties",
        "dependentSchemas",
        "if",
        "then",
        "else",
    }
)

# El tope de campos de primer nivel de una plantilla.
#
# `[PROPUESTO]` en la HU-11 (seccion 4, "Variables y configuracion"): el
# cliente todavia no lo confirma. Se aplica como **constante del dominio**
# mientras tanto, porque un tope de seguridad no puede quedar sin aplicar.
MAX_CAMPOS_POR_PLANTILLA = 30

# El tope de caracteres de la instruccion de una plantilla.
#
# `[PROPUESTO]` en la HU-11 (seccion 4): el cliente todavia no lo confirma.
# Se aplica como **constante del dominio** mientras tanto. La instruccion
# viaja en cada prompt, asi que su largo se acota.
MAX_LONGITUD_INSTRUCCION = 4000


def validar_esquema_plantilla(esquema: Any) -> None:
    """Valida el esquema de una plantilla contra el subconjunto del motor.

    Levanta `EsquemaPlantillaInvalidoError` (422) con el detalle que dice
    **que** no se admite y **donde**. No levanta nada si el esquema cumple.
    """
    if not isinstance(esquema, dict):
        raise EsquemaPlantillaInvalidoError("el esquema tiene que ser un objeto JSON")

    _validar_nodo(esquema, "")

    # El esquema de una plantilla describe **un objeto**: los campos de riesgo
    # que se le piden al modelo. Un esquema vacio es legitimo (CE-03), pero
    # tiene que seguir siendo el de un objeto.
    if "object" not in _tipos_de(esquema) and "properties" not in esquema:
        raise EsquemaPlantillaInvalidoError(
            'el esquema tiene que ser el de un objeto: `type: "object"` o con `properties`'
        )

    campos = esquema.get("properties")
    if isinstance(campos, dict) and len(campos) > MAX_CAMPOS_POR_PLANTILLA:
        raise EsquemaPlantillaInvalidoError(
            f"el esquema define {len(campos)} campos y el maximo es {MAX_CAMPOS_POR_PLANTILLA}"
        )


def validar_instruccion_plantilla(instruccion: Any) -> None:
    """Valida la instruccion de una plantilla (SP-05).

    La instruccion se envia tal cual en el prompt: es contenido, no codigo
    (CE-06), asi que no se valida su idioma ni su estilo. Lo que se acota es
    su largo.
    """
    if not isinstance(instruccion, str):
        raise InstruccionPlantillaInvalidaError("la instruccion tiene que ser un texto")
    if len(instruccion) > MAX_LONGITUD_INSTRUCCION:
        raise InstruccionPlantillaInvalidaError(
            f"la instruccion no puede superar los {MAX_LONGITUD_INSTRUCCION} caracteres"
        )


def _validar_nodo(nodo: Any, ruta: str) -> None:
    """Valida un nodo del esquema y, en profundidad, los que cuelgan de el."""
    if not isinstance(nodo, dict):
        raise EsquemaPlantillaInvalidoError(
            f"el valor de `{ruta or 'el esquema'}` tiene que ser un objeto JSON"
        )

    for clave in nodo:
        if clave in CONSTRUCCIONES_PROHIBIDAS:
            raise EsquemaPlantillaInvalidoError(
                f"la construccion `{clave}` no es soportada{_donde(ruta)}"
            )
        if clave not in CLAVES_ADMITIDAS:
            raise EsquemaPlantillaInvalidoError(
                f"la clave `{clave}` no es soportada{_donde(ruta)}"
            )

    if "type" in nodo:
        _validar_tipos(nodo["type"], ruta)
    if "properties" in nodo:
        _validar_propiedades(nodo["properties"], ruta)
    if "items" in nodo:
        _validar_nodo(nodo["items"], f"{ruta}.items" if ruta else "items")
    if "required" in nodo:
        _validar_requeridos(nodo["required"], nodo.get("properties"), ruta)
    if "enum" in nodo:
        _validar_enum(nodo["enum"], ruta)
    if "additionalProperties" in nodo and nodo["additionalProperties"] is not False:
        raise EsquemaPlantillaInvalidoError(
            f"el valor de `additionalProperties` tiene que ser `false`{_donde(ruta)}"
        )
    if "description" in nodo and not isinstance(nodo["description"], str):
        raise EsquemaPlantillaInvalidoError(
            f"`description` tiene que ser un texto{_donde(ruta)}"
        )


def _validar_tipos(valor: Any, ruta: str) -> None:
    """El `type` es un texto o una lista de textos, y todos tienen que valer."""
    if isinstance(valor, str):
        tipos = [valor]
    elif isinstance(valor, list) and all(isinstance(tipo, str) for tipo in valor):
        tipos = list(valor)
    else:
        raise EsquemaPlantillaInvalidoError(
            f"`type` tiene que ser un texto o una lista de textos{_donde(ruta)}"
        )
    for tipo in tipos:
        if not _tipo_admitido(tipo):
            raise EsquemaPlantillaInvalidoError(
                f"el tipo `{tipo}` no es soportado{_donde(ruta)}"
            )


def _tipo_admitido(tipo: str) -> bool:
    """True si el motor admite ese tipo.

    El criterio **no se reescribe**: se le pregunta al mismo validador que
    mide el resultado del analisis (`validacion_analisis`), con un valor de
    ejemplo del tipo. Si el validador lo rechaza, el tipo no esta admitido:
    asi el esquema de la plantilla y el resultado que se mide contra el no
    pueden separarse.
    """
    if tipo not in VALOR_DE_EJEMPLO:
        return False
    try:
        validar_json_esquema({"type": tipo}, VALOR_DE_EJEMPLO[tipo])
    except EsquemaAnalisisInvalidoError:
        return False
    return True


def _tipos_de(esquema: dict[str, Any]) -> list[str]:
    """Los tipos declarados en el esquema, como lista de textos."""
    valor = esquema.get("type")
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, list):
        return [tipo for tipo in valor if isinstance(tipo, str)]
    return []


def _validar_propiedades(valor: Any, ruta: str) -> None:
    """`properties` es un mapa de nombre a esquema, y cada esquema se valida."""
    if not isinstance(valor, dict):
        raise EsquemaPlantillaInvalidoError(
            f"`properties` tiene que ser un objeto JSON{_donde(ruta)}"
        )
    for nombre, subesquema in valor.items():
        _validar_nodo(subesquema, f"{ruta}.properties.{nombre}" if ruta else f"properties.{nombre}")


def _validar_requeridos(valor: Any, propiedades: Any, ruta: str) -> None:
    """`required` nombra campos que el esquema tiene que declarar.

    Es la misma semantica que aplica `validacion_analisis` al valor: un
    campo obligatorio que el esquema no declara no se puede satisfacer. Con
    `additionalProperties: false` es peor: el motor rechazaria **toda** la
    generacion restringida.
    """
    if not isinstance(valor, list) or not all(isinstance(nombre, str) for nombre in valor):
        raise EsquemaPlantillaInvalidoError(
            f"`required` tiene que ser una lista de nombres{_donde(ruta)}"
        )
    declarados = set(propiedades) if isinstance(propiedades, dict) else set()
    for nombre in valor:
        if nombre not in declarados:
            raise EsquemaPlantillaInvalidoError(
                f"el campo obligatorio `{nombre}` no esta declarado en `properties`{_donde(ruta)}"
            )


def _validar_enum(valor: Any, ruta: str) -> None:
    """`enum` es una lista no vacia de valores admitidos."""
    if not isinstance(valor, list) or not valor:
        raise EsquemaPlantillaInvalidoError(
            f"`enum` tiene que ser una lista con al menos un valor{_donde(ruta)}"
        )


def _donde(ruta: str) -> str:
    """La parte del mensaje que dice **donde** esta el problema."""
    return f", en `{ruta}`" if ruta else ""
