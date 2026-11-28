"""Pruebas de la configuracion del motor contra el Supabase local.

La escritura son funciones RPC de Postgres (migracion 016): son `security
definer` y por eso comprueban el permiso en su propio cuerpo. Un mock del
repositorio no probaria ni el ACL ni el indice unico por ambito: estas
pruebas van contra la base de verdad.

Lo que se comprueba:

1. Guardar dos veces **no** deja dos filas: el indice unico parcial por
   ambito hace que la segunda escritura actualice la primera (HU-04,
   seccion 6).
2. El ambito de organizacion exige `configuracion.editar` y el personal no
   (SP-01, suposicion 7 de la HU-04).
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from .conftest import AdministracionSupabase, UsuarioDePrueba

pytestmark = pytest.mark.integration

RUTA_MOTOR = "/api/v1/configuracion/motor"

MODELO_A = "Llama-3.2-3B-Instruct-q4f16_1-MLC"
MODELO_B = "Phi-4-mini-instruct-q4f16_1-MLC"


def _autorizado(token: str) -> dict[str, str]:
    """Las cabeceras de una peticion autenticada."""
    return {"Authorization": f"Bearer {token}"}


def _cuerpo(modelo: str, ambito: str = "usuario") -> dict[str, object]:
    """El cuerpo de un guardado."""
    return {
        "ambito": ambito,
        "modelo": modelo,
        "modo_ejecucion": "navegador_local",
        "ventana_contexto": 4096,
        "overlap_paginas": 1,
        "temperatura": 0.1,
    }


def test_guardar_dos_veces_no_deja_dos_filas(
    cliente: TestClient,
    admin: AdministracionSupabase,
    usuario_de_prueba: Callable[..., UsuarioDePrueba],
) -> None:
    """Una configuracion personal por persona: la segunda actualiza la primera."""
    usuario = usuario_de_prueba(rol="analista")

    for modelo in (MODELO_A, MODELO_B):
        respuesta = cliente.put(
            RUTA_MOTOR,
            json=_cuerpo(modelo),
            headers=_autorizado(usuario.token),
        )
        assert respuesta.status_code == 200

    filas = admin.filas("configuracion_motor", {"usuario_id": f"eq.{usuario.id}"})
    assert len(filas) == 1
    assert filas[0]["modelo"] == MODELO_B
    assert filas[0]["tamano_chunk_paginas"] == 3


def test_el_ambito_de_organizacion_exige_permiso(
    cliente: TestClient,
    usuario_de_prueba: Callable[..., UsuarioDePrueba],
) -> None:
    """SP-01: la politica del equipo exige `configuracion.editar`."""
    # El rol `auditor` tiene `configuracion.ver` pero no `configuracion.editar`.
    auditor = usuario_de_prueba(rol="auditor")

    personal = cliente.put(
        RUTA_MOTOR,
        json=_cuerpo(MODELO_A),
        headers=_autorizado(auditor.token),
    )
    assert personal.status_code == 200

    organizacion = cliente.put(
        RUTA_MOTOR,
        json=_cuerpo(MODELO_A, ambito="organizacion"),
        headers=_autorizado(auditor.token),
    )
    assert organizacion.status_code == 403
    assert organizacion.json()["errors"][0]["codigo"] == "prohibido"
