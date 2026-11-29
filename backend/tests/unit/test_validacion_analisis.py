"""Las validaciones puras del resultado del analisis (HU-07, T1).

La funcion es la que el caso de uso llama antes de persistir: el cliente no
es una frontera de confianza (CA-05). Aqui se prueba cada regla con su
error de dominio, y todos los rechazos son **422**: la peticion esta bien
formada, lo que no es valido es el resultado (SP-06, SP-07, SP-11, SP-12 y
SP-13).
"""

from copy import deepcopy

import pytest

from app.domain.errors import AnalisisInvalidoError
from app.domain.services.validacion_analisis import validar_resultado_analisis

pytestmark = pytest.mark.unit

ESQUEMA = {
    "type": "object",
    "properties": {"categoria": {"type": ["string", "null"]}},
    "required": ["categoria"],
    "additionalProperties": False,
}


def resultado() -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    bloques: list[dict[str, object]] = [
        {
            "indice": 0,
            "pagina_inicio": 1,
            "pagina_fin": 2,
            "resumen": "El primer bloque.",
            "datos_estructurados": [
                {
                    "clave": "r-1",
                    "titulo": "Hallazgo",
                    "descripcion": "Descripcion verificable",
                    "datos": {"categoria": "operativo"},
                    "evidencia": {"paginas": [2], "cita": "Cita literal"},
                    "confianza": "alta",
                }
            ],
        },
        {
            "indice": 1,
            "pagina_inicio": 2,
            "pagina_fin": 3,
            "resumen": "El segundo bloque.",
            "datos_estructurados": [],
        },
    ]
    riesgos: list[dict[str, object]] = [
        {
            "clave": "riesgo-1",
            "titulo": "Hallazgo",
            "descripcion": "Descripcion verificable",
            "datos": {"categoria": "operativo"},
            "evidencia": {"paginas": [2], "cita": "Cita literal"},
            "confianza": "alta",
        }
    ]
    return bloques, riesgos


def validar(bloques: list[dict[str, object]], riesgos: list[dict[str, object]]) -> None:
    validar_resultado_analisis(
        esquema_plantilla=ESQUEMA,
        total_paginas=3,
        paginas_por_bloque=2,
        solapamiento=1,
        bloques=bloques,
        riesgos=riesgos,
    )


def test_acepta_resultado_coherente_con_plantilla_y_rangos() -> None:
    bloques, riesgos = resultado()
    validar(bloques, riesgos)


@pytest.mark.parametrize(
    "mutar",
    [
        # El bloque no cubre el esquema de la plantilla (CA-04).
        lambda bloques, _riesgos: bloques[0]["datos_estructurados"][0].update(
            datos={"campo_inventado": "x"}
        ),
        # El rango del bloque no pertenece a ningun bloque del troceado (SP-07).
        lambda bloques, _riesgos: bloques[1].update(pagina_inicio=9, pagina_fin=9),
        # Faltan bloques (SP-06).
        lambda bloques, _riesgos: bloques.pop(),
        # La evidencia cita una pagina que ningun bloque cubrio (SP-13).
        lambda _bloques, riesgos: riesgos[0].update(evidencia={"paginas": [4], "cita": "Cita"}),
        # La clave esta repetida (SP-11).
        lambda _bloques, riesgos: riesgos.append(deepcopy(riesgos[0])),
        # El tipo del dato no es el de la plantilla.
        lambda _bloques, riesgos: riesgos[0].update(datos={"categoria": True}),
        # La cita vacia no es evidencia.
        lambda _bloques, riesgos: riesgos[0].update(evidencia={"paginas": [2], "cita": " "}),
        # El bloque sin resumen (D15).
        lambda bloques, _riesgos: bloques[0].update(resumen=42),
        # El bloque sin resumen, directamente.
        lambda bloques, _riesgos: bloques[0].pop("resumen"),
        # La confianza fuera del contrato (CA-13).
        lambda _bloques, riesgos: riesgos[0].update(confianza="altisima"),
        # La clave vacia.
        lambda _bloques, riesgos: riesgos[0].update(clave=" "),
        # La evidencia sin paginas.
        lambda _bloques, riesgos: riesgos[0].update(evidencia={"paginas": [], "cita": "Cita"}),
        # Los datos del bloque no son la lista de riesgos.
        lambda bloques, _riesgos: bloques[0].update(datos_estructurados={}),
    ],
)
def test_rechaza_salidas_incoherentes(mutar) -> None:
    bloques, riesgos = resultado()
    mutar(bloques, riesgos)
    with pytest.raises(AnalisisInvalidoError):
        validar(bloques, riesgos)


def test_todo_rechazo_es_422() -> None:
    """CA-04 y CA-05: el rechazo es 422, no 400 ni 500."""
    bloques, riesgos = resultado()
    riesgos[0].update(evidencia={"paginas": [4], "cita": "Cita"})

    with pytest.raises(AnalisisInvalidoError) as excepcion:
        validar(bloques, riesgos)

    assert excepcion.value.status_http == 422
    assert excepcion.value.codigo == "riesgo_analisis_invalido"


def test_acepta_bloques_subdivididos_dentro_de_un_bloque_esperado() -> None:
    """El navegador puede partir un bloque cuando el texto no cabe en la ventana.

    Los rangos esperados son (1, 2) y (2, 3). Un bloque subdividido son
    sub-rangos de esos: el analisis tiene que aceptarlo.
    """
    bloques, riesgos = resultado()
    subdividos = [
        {**bloques[0], "indice": 0, "pagina_inicio": 1, "pagina_fin": 1, "datos_estructurados": []},
        {**bloques[0], "indice": 1, "pagina_inicio": 2, "pagina_fin": 2},
        {**bloques[1], "indice": 2, "pagina_inicio": 2, "pagina_fin": 3},
    ]
    validar(subdividos, riesgos)


def test_rechaza_un_bloque_con_paginas_fuera_de_los_rangos_esperados() -> None:
    bloques, riesgos = resultado()
    bloques[0]["pagina_inicio"] = 9
    bloques[0]["pagina_fin"] = 9
    with pytest.raises(AnalisisInvalidoError) as excepcion:
        validar(bloques, riesgos)
    assert "no pertenecen" in str(excepcion.value)


def test_rechaza_bloques_que_no_cubren_las_mismas_paginas() -> None:
    """Un bloque que se salta una pagina deja paginas sin cubrir."""
    bloques, riesgos = resultado()
    bloques[0]["datos_estructurados"] = []
    bloques[0]["pagina_inicio"] = 1
    bloques[0]["pagina_fin"] = 1
    bloques[1]["pagina_inicio"] = 3
    bloques[1]["pagina_fin"] = 3
    with pytest.raises(AnalisisInvalidoError) as excepcion:
        validar(bloques, riesgos)
    assert "no son las que cubren" in str(excepcion.value)


def test_el_rechazo_dice_que_fallo_y_donde() -> None:
    """El mensaje lleva la ruta del dato: sin eso, un 422 no dice que corregir."""
    bloques, riesgos = resultado()
    riesgos[0].update(evidencia={"paginas": [4], "cita": "Cita"})

    with pytest.raises(AnalisisInvalidoError) as excepcion:
        validar(bloques, riesgos)

    assert "$riesgos[0].evidencia.paginas" in excepcion.value.mensaje


def test_el_rechazo_dice_que_las_paginas_no_cubren_lo_esperado() -> None:
    """SP-06: si faltan paginas, el rechazo lo dice.

    Con la subdivision por tokens el numero de bloques puede ser mayor, pero
    las paginas cubiertas tienen que ser las mismas.
    """
    bloques, riesgos = resultado()
    bloques.pop()

    with pytest.raises(AnalisisInvalidoError) as excepcion:
        validar(bloques, riesgos)

    assert excepcion.value.codigo == "bloques_analisis_invalidos"
    assert "no son las que cubren" in excepcion.value.mensaje


def test_el_esquema_aplica_enum_y_tipo_como_lista() -> None:
    """D16: `enum` y `type` como lista son parte del subconjunto."""
    esquema = {
        "type": "object",
        "properties": {
            "categoria": {"type": ["string", "null"], "enum": ["operativo", "tecnico"]},
        },
        "required": ["categoria"],
        "additionalProperties": False,
    }
    bloques, riesgos = resultado()
    riesgo = riesgos[0]
    riesgo["datos"] = {"categoria": "otro"}
    bloques[0]["datos_estructurados"][0]["datos"] = {"categoria": "otro"}

    with pytest.raises(AnalisisInvalidoError):
        validar_resultado_analisis(
            esquema_plantilla=esquema,
            total_paginas=3,
            paginas_por_bloque=2,
            solapamiento=1,
            bloques=bloques,
            riesgos=riesgos,
        )

    # `null` esta en la lista de tipos, pero el enum no lo admite: el enum
    # manda. Una plantilla que admita null tiene que ponerlo en el enum.
    riesgo["datos"] = {"categoria": None}
    bloques[0]["datos_estructurados"][0]["datos"] = {"categoria": None}
    with pytest.raises(AnalisisInvalidoError):
        validar_resultado_analisis(
            esquema_plantilla=esquema,
            total_paginas=3,
            paginas_por_bloque=2,
            solapamiento=1,
            bloques=bloques,
            riesgos=riesgos,
        )

    riesgo["datos"] = {"categoria": "operativo"}
    bloques[0]["datos_estructurados"][0]["datos"] = {"categoria": "operativo"}
    validar_resultado_analisis(
        esquema_plantilla=esquema,
        total_paginas=3,
        paginas_por_bloque=2,
        solapamiento=1,
        bloques=bloques,
        riesgos=riesgos,
    )


def test_el_esquema_aplica_las_reglas_de_texto() -> None:
    """D16: el subconjunto de JSON Schema incluye largo y patron."""
    esquema = {
        "type": "object",
        "properties": {
            "codigo": {"type": "string", "minLength": 3, "maxLength": 5},
            "referencia": {"type": "string", "pattern": "[A-Z]{3}-[0-9]{2}"},
        },
        "required": ["codigo", "referencia"],
        "additionalProperties": False,
    }
    bloques, riesgos = resultado()
    riesgo = riesgos[0]
    riesgo["datos"] = {"codigo": "AB", "referencia": "ABC-01"}
    bloques[0]["datos_estructurados"][0]["datos"] = {"codigo": "AB", "referencia": "ABC-01"}

    with pytest.raises(AnalisisInvalidoError):
        validar_resultado_analisis(
            esquema_plantilla=esquema,
            total_paginas=3,
            paginas_por_bloque=2,
            solapamiento=1,
            bloques=bloques,
            riesgos=riesgos,
        )

    riesgo["datos"] = {"codigo": "ABCD", "referencia": "abc-01"}
    bloques[0]["datos_estructurados"][0]["datos"] = {"codigo": "ABCD", "referencia": "abc-01"}
    with pytest.raises(AnalisisInvalidoError):
        validar_resultado_analisis(
            esquema_plantilla=esquema,
            total_paginas=3,
            paginas_por_bloque=2,
            solapamiento=1,
            bloques=bloques,
            riesgos=riesgos,
        )

    riesgo["datos"] = {"codigo": "ABCD", "referencia": "ABC-01"}
    bloques[0]["datos_estructurados"][0]["datos"] = {"codigo": "ABCD", "referencia": "ABC-01"}
    validar_resultado_analisis(
        esquema_plantilla=esquema,
        total_paginas=3,
        paginas_por_bloque=2,
        solapamiento=1,
        bloques=bloques,
        riesgos=riesgos,
    )
