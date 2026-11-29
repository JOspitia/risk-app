"""Validaciones puras del resultado del pipeline contra contrato y plantilla.

Las reglas son las de `HU-07` (CA-04, CA-05, CA-13) y las del contrato del
resultado: **el cliente no es una frontera de confianza**, asi que aqui se
revalida todo lo que el navegador ya valido.

**Los fallos son 422.** La peticion esta bien formada; lo que no es valido es
el resultado. Cada fallo tiene su error de dominio con su semantica propia
(`app.domain.errors`), no un error generico.

**Los mensajes dicen que fallo y donde.** El patron es el de la ruta del
dato: `$bloques[1].datos_estructurados[0].evidencia.paginas`. Sin eso, un
rechazo de 422 no dice ni que parte del resultado hay que corregir.

**La forma que se valida es la que se persiste.** Cada bloque lleva su
`indice`, su rango de paginas, su `resumen` y sus `datos_estructurados`: los
riesgos que el bloque produjo. El navegador produce por bloque un `resumen` y
una lista de `riesgos`, y el mapeo de nombres esta en el caso de uso
(`app.application.use_cases.documentos`).
"""

from __future__ import annotations

import re
from typing import Any

from app.domain.errors import (
    BloquesAnalisisInvalidosError,
    EsquemaAnalisisInvalidoError,
    RiesgoAnalisisInvalidoError,
)
from app.domain.services.chunking import rangos_de_paginas

# Los tres valores de confianza que permite el contrato del resultado.
CONFIANZAS_PERMITIDAS = frozenset({"alta", "media", "baja"})


def validar_json_esquema(esquema: dict[str, Any], valor: Any, ruta: str = "$plantilla") -> None:
    """Valida el subconjunto JSON Schema usado por las plantillas de extracción.

    El subconjunto es el que las plantillas de extraccion usan: `type` (que
    puede ser una lista), `enum`, `const`, `properties`, `required`,
    `additionalProperties`, `items`, `minItems`, `maxItems`, `minLength`,
    `maxLength` y `pattern`.

    Lo que **no** se implementa es `oneOf`, `anyOf` y `allOf`: una plantilla
    que los use no tendria su regla aplicada. Es un limite conocido del
    subconjunto, no un olvido.
    """
    tipos = esquema.get("type")
    tipos_aceptados = tipos if isinstance(tipos, list) else [tipos] if tipos else []
    if tipos_aceptados and not any(_coincide_tipo(tipo, valor) for tipo in tipos_aceptados):
        raise EsquemaAnalisisInvalidoError(f"{ruta}: tipo de dato no permitido por la plantilla")

    if "enum" in esquema and valor not in esquema["enum"]:
        raise EsquemaAnalisisInvalidoError(f"{ruta}: valor no permitido por la plantilla")

    if "const" in esquema and valor != esquema["const"]:
        raise EsquemaAnalisisInvalidoError(f"{ruta}: valor no permitido por la plantilla")

    if isinstance(valor, str):
        _validar_texto(esquema, valor, ruta)

    if isinstance(valor, dict):
        propiedades = esquema.get("properties", {})
        for requerido in esquema.get("required", []):
            if requerido not in valor:
                raise EsquemaAnalisisInvalidoError(f"{ruta}.{requerido}: campo obligatorio")
        if esquema.get("additionalProperties") is False:
            desconocidas = valor.keys() - propiedades.keys()
            if desconocidas:
                raise EsquemaAnalisisInvalidoError(
                    f"{ruta}.{sorted(desconocidas)[0]}: campo no definido en la plantilla"
                )
        for clave, dato in valor.items():
            subesquema = propiedades.get(clave)
            if isinstance(subesquema, dict):
                validar_json_esquema(subesquema, dato, f"{ruta}.{clave}")

    if isinstance(valor, list):
        elemento = esquema.get("items")
        if isinstance(elemento, dict):
            for indice, dato in enumerate(valor):
                validar_json_esquema(elemento, dato, f"{ruta}[{indice}]")
        if "minItems" in esquema and len(valor) < esquema["minItems"]:
            raise EsquemaAnalisisInvalidoError(
                f"{ruta}: contiene menos elementos de los permitidos"
            )
        if "maxItems" in esquema and len(valor) > esquema["maxItems"]:
            raise EsquemaAnalisisInvalidoError(f"{ruta}: contiene mas elementos de los permitidos")


def _validar_texto(esquema: dict[str, Any], valor: str, ruta: str) -> None:
    """Las reglas de texto: largo minimo y maximo, y patron."""
    minimo = esquema.get("minLength")
    if isinstance(minimo, int) and len(valor) < minimo:
        raise EsquemaAnalisisInvalidoError(f"{ruta}: el texto es mas corto que el permitido")
    maximo = esquema.get("maxLength")
    if isinstance(maximo, int) and len(valor) > maximo:
        raise EsquemaAnalisisInvalidoError(f"{ruta}: el texto es mas largo que el permitido")
    patron = esquema.get("pattern")
    if isinstance(patron, str) and re.fullmatch(patron, valor) is None:
        raise EsquemaAnalisisInvalidoError(f"{ruta}: el texto no cumple el patron de la plantilla")


def _coincide_tipo(tipo: str, valor: Any) -> bool:
    return {
        "object": lambda: isinstance(valor, dict),
        "array": lambda: isinstance(valor, list),
        "string": lambda: isinstance(valor, str),
        "integer": lambda: isinstance(valor, int) and not isinstance(valor, bool),
        "number": lambda: isinstance(valor, (int, float)) and not isinstance(valor, bool),
        "boolean": lambda: isinstance(valor, bool),
        "null": lambda: valor is None,
    }.get(tipo, lambda: False)()


def validar_riesgo(
    riesgo: Any,
    *,
    esquema_plantilla: dict[str, Any],
    paginas_permitidas: set[int],
    ruta: str,
) -> None:
    """Valida el envoltorio de un riesgo y sus datos contra la plantilla.

    `paginas_permitidas` son las paginas que el analisis cubre: para un
    riesgo de un bloque, las de ese bloque; para un riesgo del analisis, las
    de todos los bloques (SP-12 y SP-13).
    """
    if not isinstance(riesgo, dict):
        raise RiesgoAnalisisInvalidoError(f"{ruta}: el riesgo debe ser un objeto")

    clave = riesgo.get("clave")
    if not isinstance(clave, str) or not clave.strip():
        raise RiesgoAnalisisInvalidoError(f"{ruta}.clave: la clave del riesgo es obligatoria")

    for campo in ("titulo", "descripcion"):
        valor = riesgo.get(campo)
        if not isinstance(valor, str) or not valor.strip():
            raise RiesgoAnalisisInvalidoError(f"{ruta}.{campo}: es obligatorio")

    if riesgo.get("confianza") not in CONFIANZAS_PERMITIDAS:
        raise RiesgoAnalisisInvalidoError(f"{ruta}.confianza: valor no permitido")

    evidencia = riesgo.get("evidencia")
    if not isinstance(evidencia, dict):
        raise RiesgoAnalisisInvalidoError(f"{ruta}.evidencia: es obligatoria")
    paginas = evidencia.get("paginas")
    if not isinstance(paginas, list) or not paginas:
        raise RiesgoAnalisisInvalidoError(f"{ruta}.evidencia.paginas: son obligatorias")
    for pagina in paginas:
        if not isinstance(pagina, int) or isinstance(pagina, bool):
            raise RiesgoAnalisisInvalidoError(
                f"{ruta}.evidencia.paginas: la pagina no es un numero"
            )
        if pagina not in paginas_permitidas:
            raise RiesgoAnalisisInvalidoError(
                f"{ruta}.evidencia.paginas: la pagina {pagina} no esta cubierta por el analisis"
            )
    cita = evidencia.get("cita")
    if not isinstance(cita, str) or not cita.strip():
        raise RiesgoAnalisisInvalidoError(f"{ruta}.evidencia.cita: la cita es obligatoria")

    datos = riesgo.get("datos")
    if not isinstance(datos, dict):
        raise RiesgoAnalisisInvalidoError(f"{ruta}.datos: es obligatorio")
    validar_json_esquema(esquema_plantilla, datos, f"{ruta}.datos")


def validar_resultado_analisis(
    *,
    esquema_plantilla: dict[str, Any],
    total_paginas: int,
    paginas_por_bloque: int,
    solapamiento: int,
    bloques: list[dict[str, Any]],
    riesgos: list[dict[str, Any]],
) -> None:
    """Rechaza el conjunto completo si bloques, evidencias o datos no son coherentes.

    `bloques` viene en la forma que se persiste: `indice`, `pagina_inicio`,
    `pagina_fin`, `resumen` y `datos_estructurados` (los riesgos del bloque).
    `riesgos` es la lista consolidada del analisis.
    """
    rangos_esperados = rangos_de_paginas(total_paginas, paginas_por_bloque, solapamiento)
    rangos_recibidos: set[tuple[int, int]] = set()
    paginas_cubiertas: set[int] = set()
    for indice, bloque in enumerate(bloques):
        inicio = bloque.get("pagina_inicio")
        fin = bloque.get("pagina_fin")
        if not isinstance(inicio, int) or not isinstance(fin, int):
            raise BloquesAnalisisInvalidosError(
                f"$bloques[{indice}]: el rango de paginas no es un numero"
            )
        if bloque.get("indice") != indice:
            raise BloquesAnalisisInvalidosError(
                f"$bloques[{indice}]: se esperaba el indice {indice} "
                f"y llego {bloque.get('indice')}"
            )
        # El navegador puede **subdividir** un bloque cuando el texto no cabe
        # en la ventana del modelo (SKILL 10.2.2). El rango recibido tiene que
        # estar dentro de un bloque esperado, no ser exactamente el mismo: si
        # se exigiera el mismo numero de bloques, un documento largo perderia
        # el analisis entero al final, despues de los minutos de inferencia.
        if not any(inicio >= esperado[0] and fin <= esperado[1] for esperado in rangos_esperados):
            raise BloquesAnalisisInvalidosError(
                f"$bloques[{indice}]: las paginas {inicio}-{fin} no pertenecen "
                f"a ningun bloque esperado"
            )
        rangos_recibidos.add((inicio, fin))
        paginas_cubiertas.update(range(inicio, fin + 1))

        if not isinstance(bloque.get("resumen"), str):
            raise BloquesAnalisisInvalidosError(f"$bloques[{indice}].resumen: debe ser texto")

        # Los datos estructurados del bloque son los riesgos que produjo: cada
        # uno cumple el envoltorio del contrato y su `datos` cumple el esquema
        # de la plantilla (CA-04 y CA-13).
        riesgos_del_bloque = bloque.get("datos_estructurados")
        if not isinstance(riesgos_del_bloque, list):
            raise BloquesAnalisisInvalidosError(
                f"$bloques[{indice}].datos_estructurados: deben ser los riesgos del bloque"
            )
        paginas_del_bloque = set(range(inicio, fin + 1))
        claves_del_bloque: set[str] = set()
        for posicion, riesgo in enumerate(riesgos_del_bloque):
            ruta = f"$bloques[{indice}].datos_estructurados[{posicion}]"
            validar_riesgo(
                riesgo,
                esquema_plantilla=esquema_plantilla,
                paginas_permitidas=paginas_del_bloque,
                ruta=ruta,
            )
            clave = str(riesgo["clave"])
            if clave in claves_del_bloque:
                raise RiesgoAnalisisInvalidoError(
                    f"$bloques[{indice}].datos_estructurados[{posicion}]: "
                    f"la clave '{clave}' esta repetida en el bloque"
                )
            claves_del_bloque.add(clave)

    # Las paginas cubiertas por los bloques recibidos tienen que ser las mismas
    # que cubren los esperados: ni una de menos, ni una de mas. Un bloque que
    # se salta una pagina deja paginas sin analizar.
    paginas_esperadas: set[int] = set()
    for inicio_esperado, fin_esperado in rangos_esperados:
        paginas_esperadas.update(range(inicio_esperado, fin_esperado + 1))
    if paginas_cubiertas != paginas_esperadas:
        raise BloquesAnalisisInvalidosError(
            "$bloques: las paginas cubiertas por los bloques recibidos no son "
            "las que cubren los bloques esperados"
        )

    claves: set[str] = set()
    for indice, riesgo in enumerate(riesgos):
        validar_riesgo(
            riesgo,
            esquema_plantilla=esquema_plantilla,
            paginas_permitidas=paginas_cubiertas,
            ruta=f"$riesgos[{indice}]",
        )
        clave = str(riesgo["clave"])
        if clave in claves:
            raise RiesgoAnalisisInvalidoError(
                f"$riesgos[{indice}]: la clave '{clave}' ya existe en el analisis"
            )
        claves.add(clave)
