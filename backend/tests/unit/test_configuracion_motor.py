"""Pruebas de la configuracion del motor IA (HU-04).

Una prueba por criterio de aceptacion y una por camino de error. Cuando un
criterio y un camino son **el mismo comportamiento**, la prueba los cubre a
los dos y asi lo dice:

| Prueba | Cubre |
|---|---|
| `test_sin_configuracion_devuelve_los_defaults` | CA-08, SP-07 |
| `test_la_configuracion_del_usuario_pisa_la_de_la_organizacion` | CA-01 |
| `test_el_tamano_de_bloque_es_el_derivado_y_no_el_del_cliente` | CA-02 |
| `test_una_ventana_incompatible_con_el_modelo_es_422` | CA-02, SP-06 |
| `test_un_modelo_inexistente_es_422_y_no_se_guarda_nada` | CA-03, SP-02 |
| `test_borrar_la_personal_deja_la_de_la_organizacion` | CA-04 |
| `test_el_ambito_de_organizacion_exige_permiso` | CA-05, SP-01 |
| `test_la_sugerencia_no_se_guarda_sola` | CA-06 |
| `test_un_modelo_que_no_cabe_en_el_equipo_se_guarda` | CA-07, SP-03 |
| `test_la_configuracion_guardada_se_aplica_sin_reiniciar` | CA-09 |
| `test_el_cambio_de_organizacion_queda_auditado` | CA-10 |
| `test_el_modo_servidor_no_existe` | CA-11 |
| `test_una_temperatura_fuera_de_rango_es_422` | SP-04 |
| `test_un_solapamiento_mayor_que_el_bloque_es_422` | SP-05 |
| `test_un_modelo_retirado_se_sigue_leyendo_pero_no_se_guarda` | SP-08 |
| `test_con_dos_organizaciones_se_usa_la_del_contexto_activo` | SP-09 |

La base es falsa pero **no es un mock del repositorio**: es un mock del
transporte HTTP. El repositorio, el mapeo de filas y las consultas se
ejecutan de verdad contra las filas que la base falsa devuelve.

Los caminos que son **del navegador** se prueban en el frontend: la
deteccion de la capacidad del equipo (WebGPU) y la advertencia con la cifra
concreta no tienen nada que ver con el backend.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from .conftest import (
    MEMBRESIA_DE_PRUEBA,
    ORGANIZACION_ID,
    PERFIL_DE_PRUEBA,
    USUARIO_ID,
)

pytestmark = pytest.mark.unit

# El otro modelo recomendado para extraccion estructurada.
MODELO_LIGERO = "Llama-3.2-3B-Instruct-q4f16_1-MLC"
MODELO_FUERTE = "Phi-4-mini-instruct-q4f16_1-MLC"
# El mas pesado del catalogo: 3400 MB de VRAM estimada.
MODELO_PESADO = "Qwen3-4B-q4f16_1-MLC"
# Un modelo que no esta en el catalogo: se retiro en una version nueva.
MODELO_RETIRADO = "modelo-retirado-q4f16_1-MLC"

OTRA_ORGANIZACION_ID = "c41a0000-0000-4000-8000-000000000002"


def _fila(
    *,
    ambito: str = "usuario",
    modelo: str = MODELO_LIGERO,
    usuario_id: str | None = None,
    organizacion_id: str | None = None,
    tamano_chunk_paginas: int = 3,
    overlap_paginas: int = 1,
    ventana_contexto: int = 4096,
    temperatura: float = 0.1,
) -> dict[str, Any]:
    """Una fila de `configuracion_motor`, como la devuelve la base."""
    return {
        "usuario_id": usuario_id if ambito == "usuario" else None,
        "organizacion_id": organizacion_id if ambito == "organizacion" else None,
        "ambito": ambito,
        "modelo": modelo,
        "modo_ejecucion": "navegador_local",
        "tamano_chunk_paginas": tamano_chunk_paginas,
        "overlap_paginas": overlap_paginas,
        "ventana_contexto": ventana_contexto,
        "temperatura": temperatura,
    }


def _cuerpo(**cambios: Any) -> dict[str, Any]:
    """El cuerpo de un guardado, con lo que el caso de uso espera."""
    cuerpo: dict[str, Any] = {
        "ambito": "usuario",
        "modelo": MODELO_LIGERO,
        "modo_ejecucion": "navegador_local",
        "ventana_contexto": 4096,
        "overlap_paginas": 1,
        "temperatura": 0.1,
    }
    cuerpo.update(cambios)
    return cuerpo


def _guardar(cliente: TestClient, token: str, **cambios: Any) -> Any:
    """Un `PUT` de la configuracion."""
    return cliente.put(
        "/api/v1/configuracion/motor",
        json=_cuerpo(**cambios),
        headers={"Authorization": f"Bearer {token}"},
    )


def _consultar(cliente: TestClient, token: str, ambito: str | None = None) -> Any:
    """Un `GET` de la configuracion efectiva (o de un ambito)."""
    params = {} if ambito is None else {"ambito": ambito}
    return cliente.get(
        "/api/v1/configuracion/motor",
        params=params,
        headers={"Authorization": f"Bearer {token}"},
    )


class TestLaConfiguracionEfectiva:
    """CA-01, CA-08, SP-07: que se ve y de donde sale."""

    def test_sin_configuracion_devuelve_los_defaults(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-08 y SP-07: los defaults, con `origen_modelo = default`."""
        token = token_de_prueba()
        respuesta = _consultar(cliente, token)

        assert respuesta.status_code == 200
        datos = respuesta.json()["data"]
        assert datos["modelo"] == MODELO_FUERTE
        assert datos["origen_modelo"] == "default"
        assert datos["modo_ejecucion"] == "navegador_local"
        assert datos["ventana_contexto"] == 4096
        assert datos["tamano_chunk_paginas"] == 3
        assert datos["tamano_chunk_paginas_calculado"] is True
        assert datos["overlap_paginas"] == 1
        assert datos["temperatura"] == 0.10
        assert base_de_datos.configuraciones == []

    def test_la_configuracion_del_usuario_pisa_la_de_la_organizacion(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-01: gana la personal, y la respuesta dice de donde sale."""
        base_de_datos.configuraciones = [
            _fila(
                ambito="organizacion",
                modelo=MODELO_FUERTE,
                organizacion_id=ORGANIZACION_ID,
            ),
            _fila(ambito="usuario", modelo=MODELO_LIGERO, usuario_id=USUARIO_ID),
        ]

        respuesta = _consultar(cliente, token_de_prueba())

        assert respuesta.status_code == 200
        datos = respuesta.json()["data"]
        assert datos["modelo"] == MODELO_LIGERO
        assert datos["origen_modelo"] == "usuario"


class TestElTamanoDeBloque:
    """CA-02: el tamano de bloque se calcula, no se escribe."""

    def test_el_tamano_de_bloque_es_el_derivado_y_no_el_del_cliente(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-02: lo que mando el cliente se ignora (CE-01)."""
        respuesta = _guardar(
            cliente,
            token_de_prueba(),
            tamano_chunk_paginas=10,
        )

        assert respuesta.status_code == 200
        assert respuesta.json()["data"]["tamano_chunk_paginas"] == 3
        guardada = base_de_datos.configuraciones[0]
        assert guardada["tamano_chunk_paginas"] == 3

    def test_una_ventana_incompatible_con_el_modelo_es_422(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-02 y SP-06: la ventana no puede ser mayor que la del modelo."""
        respuesta = _guardar(cliente, token_de_prueba(), ventana_contexto=200_000)

        assert respuesta.status_code == 422
        assert respuesta.json()["errors"][0]["codigo"] == "ventana_de_contexto_invalida"
        assert base_de_datos.guardados_de_configuracion == []


class TestLaValidacionDelGuardado:
    """CA-03, SP-02, SP-04, SP-05 y CA-11: lo que no se guarda."""

    def test_un_modelo_inexistente_es_422_y_no_se_guarda_nada(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-03 y SP-02: el modelo se valida contra la lista cerrada."""
        respuesta = _guardar(cliente, token_de_prueba(), modelo="../../etc/passwd")

        assert respuesta.status_code == 422
        assert respuesta.json()["errors"][0]["codigo"] == "modelo_desconocido"
        assert base_de_datos.guardados_de_configuracion == []

    def test_una_temperatura_fuera_de_rango_es_422(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """SP-04: la temperatura esta fuera del rango."""
        respuesta = _guardar(cliente, token_de_prueba(), temperatura=1.5)

        assert respuesta.status_code == 422
        assert respuesta.json()["errors"][0]["codigo"] == "temperatura_fuera_de_rango"
        assert base_de_datos.guardados_de_configuracion == []

    def test_un_solapamiento_mayor_que_el_bloque_es_422(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """SP-05: el solapamiento tiene que ser menor que el bloque derivado."""
        respuesta = _guardar(cliente, token_de_prueba(), overlap_paginas=3)

        assert respuesta.status_code == 422
        assert respuesta.json()["errors"][0]["codigo"] == "solapamiento_invalido"
        assert base_de_datos.guardados_de_configuracion == []

    def test_el_modo_servidor_no_existe(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-11: `servidor_python` no describe nada real en la v1."""
        respuesta = _guardar(cliente, token_de_prueba(), modo_ejecucion="servidor_python")

        assert respuesta.status_code == 422
        assert respuesta.json()["errors"][0]["codigo"] == "modo_ejecucion_invalido"
        assert base_de_datos.guardados_de_configuracion == []


class TestElAmbitoDeOrganizacion:
    """CA-04, CA-05, SP-01 y SP-09: quien puede cambiar que."""

    def test_el_ambito_de_organizacion_exige_permiso(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-05 y SP-01: sin `configuracion.editar` es 403 y nada se toca."""
        base_de_datos.permisos = [
            permiso
            for permiso in base_de_datos.permisos
            if permiso != "configuracion.editar"
        ]
        base_de_datos.configuraciones = [
            _fila(ambito="usuario", modelo=MODELO_LIGERO, usuario_id=USUARIO_ID)
        ]

        respuesta = _guardar(
            cliente,
            token_de_prueba(),
            ambito="organizacion",
            modelo=MODELO_PESADO,
        )

        assert respuesta.status_code == 403
        assert respuesta.json()["errors"][0]["codigo"] == "prohibido"
        assert base_de_datos.guardados_de_configuracion == []
        # La configuracion personal no se ve afectada.
        assert base_de_datos.configuraciones[0]["modelo"] == MODELO_LIGERO

    def test_borrar_la_personal_deja_la_de_la_organizacion(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-04: al borrar, vuelve a aplicar la de la organizacion."""
        base_de_datos.configuraciones = [
            _fila(
                ambito="organizacion",
                modelo=MODELO_FUERTE,
                organizacion_id=ORGANIZACION_ID,
            )
        ]
        token = token_de_prueba()
        assert _guardar(cliente, token).status_code == 200

        borrado = cliente.delete(
            "/api/v1/configuracion/motor",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert borrado.status_code == 200
        assert borrado.json()["data"]["modelo"] == MODELO_FUERTE
        assert borrado.json()["data"]["origen_modelo"] == "organizacion"

        consulta = _consultar(cliente, token)
        assert consulta.json()["data"]["modelo"] == MODELO_FUERTE
        assert consulta.json()["data"]["origen_modelo"] == "organizacion"

    def test_con_dos_organizaciones_se_usa_la_del_contexto_activo(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """SP-09: manda la organizacion del contexto activo."""
        # La organizacion efectiva sale de la **membresia** (ADR-33): es la
        # que el contexto de auditoria lleva y la que decide el ambito.
        base_de_datos.membresia = {
            **MEMBRESIA_DE_PRUEBA,
            "organizacion_id": OTRA_ORGANIZACION_ID,
        }
        base_de_datos.perfil = {**PERFIL_DE_PRUEBA, "organizacion_id": OTRA_ORGANIZACION_ID}
        base_de_datos.configuraciones = [
            _fila(
                ambito="organizacion",
                modelo=MODELO_FUERTE,
                organizacion_id=ORGANIZACION_ID,
            ),
            _fila(
                ambito="organizacion",
                modelo=MODELO_LIGERO,
                organizacion_id=OTRA_ORGANIZACION_ID,
            ),
        ]

        respuesta = _consultar(cliente, token_de_prueba())

        assert respuesta.status_code == 200
        datos = respuesta.json()["data"]
        assert datos["modelo"] == MODELO_LIGERO
        assert datos["origen_modelo"] == "organizacion"


class TestLaSugerenciaYElEquipo:
    """CA-06, CA-07 y SP-03: la sugerencia y la capacidad del equipo."""

    def test_la_sugerencia_no_se_guarda_sola(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-06: el sistema propone, pero no guarda nada por su cuenta."""
        respuesta = _consultar(cliente, token_de_prueba())

        assert respuesta.status_code == 200
        datos = respuesta.json()["data"]
        assert datos["modelo_sugerido"] != ""
        # Consultar no escribe: la sugerencia la confirma la persona.
        assert base_de_datos.guardados_de_configuracion == []
        assert base_de_datos.configuraciones == []

    def test_un_modelo_que_no_cabe_en_el_equipo_se_guarda(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-07 y SP-03: la VRAM del equipo es una sugerencia, no un error.

        La deteccion de la capacidad es del navegador y es aproximada: el
        backend no puede negarse a guardar un modelo porque el equipo no lo
        declared. La advertencia con la cifra la pone la interfaz.
        """
        respuesta = _guardar(cliente, token_de_prueba(), modelo=MODELO_PESADO)

        assert respuesta.status_code == 200
        assert respuesta.json()["data"]["modelo"] == MODELO_PESADO
        assert base_de_datos.configuraciones[0]["modelo"] == MODELO_PESADO


class TestLaGuardadaYLaAuditoria:
    """CA-09 y CA-10: se aplica sin reiniciar y queda auditado."""

    def test_la_configuracion_guardada_se_aplica_sin_reiniciar(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        """CA-09: la lectura siguiente trae los valores nuevos."""
        token = token_de_prueba()
        assert _guardar(cliente, token, modelo=MODELO_PESADO, temperatura=0.2).status_code == 200

        datos = _consultar(cliente, token).json()["data"]

        assert datos["modelo"] == MODELO_PESADO
        assert datos["temperatura"] == 0.2
        assert datos["origen_modelo"] == "usuario"

    def test_el_cambio_de_organizacion_queda_auditado(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """CA-10: que parametro, que valor anterior, que valor nuevo y quien."""
        base_de_datos.configuraciones = [
            _fila(
                ambito="organizacion",
                modelo=MODELO_FUERTE,
                organizacion_id=ORGANIZACION_ID,
            )
        ]

        respuesta = _guardar(
            cliente,
            token_de_prueba(),
            ambito="organizacion",
            modelo=MODELO_LIGERO,
        )

        assert respuesta.status_code == 200
        assert len(base_de_datos.auditoria) == 1
        evento = base_de_datos.auditoria[0]
        assert evento["accion"] == "configuracion.motor.guardada"
        assert evento["usuario_id"] == USUARIO_ID
        assert evento["organizacion_id"] == ORGANIZACION_ID
        assert evento["detalles"]["ambito"] == "organizacion"
        cambios = {
            cambio["parametro"]: cambio
            for cambio in evento["detalles"]["parametros"]
        }
        assert cambios["modelo"]["valor_anterior"] == MODELO_FUERTE
        assert cambios["modelo"]["valor_nuevo"] == MODELO_LIGERO


class TestUnModeloRetirado:
    """SP-08: se sigue leyendo, pero ya no se puede guardar."""

    def test_un_modelo_retirado_se_sigue_leyendo_pero_no_se_guarda(
        self,
        cliente: TestClient,
        base_de_datos: Any,
        token_de_prueba: Any,
    ) -> None:
        """SP-08: la configuracion guardada sigue valida para leer."""
        base_de_datos.configuraciones = [
            _fila(ambito="usuario", modelo=MODELO_RETIRADO, usuario_id=USUARIO_ID)
        ]
        token = token_de_prueba()

        consulta = _consultar(cliente, token)

        assert consulta.status_code == 200
        assert consulta.json()["data"]["modelo"] == MODELO_RETIRADO
        assert consulta.json()["data"]["modelo_disponible"] is False

        guardado = _guardar(cliente, token, modelo=MODELO_RETIRADO)

        assert guardado.status_code == 422
        assert guardado.json()["errors"][0]["codigo"] == "modelo_desconocido"
