"""El resultado del analisis contra el Supabase local (HU-07, T1).

Aqui no hay dobles: la peticion entra por HTTP, el caso de uso valida y la
base persiste. Lo que se comprueba es lo que el contrato exige:

- un resultado valido se persiste **completo** (documento completado,
  bloques con sus rangos, analisis con su resumen ejecutivo),
- un resultado invalido se rechaza con **422** y **no persiste nada**
  (CA-04, CA-05, CA-08, CA-13 y SP-06 a SP-13),
- el trabajo, si existe, se cierra con el analisis (ADR-29, ADR-47).
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from .conftest import AdministracionSupabase, UsuarioDePrueba

pytestmark = pytest.mark.integration

# El troceado por defecto (3 paginas por bloque, solapamiento 1) produce
# estos rangos para un documento de cinco paginas.
TOTAL_PAGINAS = 5
RANGOS = [(1, 3), (3, 5)]


def _registrar(cliente: TestClient, usuario: UsuarioDePrueba, **cambios: object) -> str:
    """Registra el documento y devuelve su identificador."""
    cuerpo: dict[str, object] = {
        "nombre_archivo": "informe.pdf",
        "hash_sha256": "a" * 64,
        "total_paginas": TOTAL_PAGINAS,
        "tamano_bytes": 256,
        "tipo_mime": "application/pdf",
        "servicio": "Example service",
        "version_servicio": "1.0",
        "nombre_evaluacion": "Example report",
        "owner_defecto_nombre": "Test Owner",
        "owner_defecto_email": "owner@example.com",
    }
    cuerpo.update(cambios)
    respuesta = cliente.post(
        "/api/v1/documentos",
        json=cuerpo,
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert respuesta.status_code == 201, respuesta.text
    return str(respuesta.json()["data"]["documento_id"])


def _plantilla(cliente: TestClient, usuario: UsuarioDePrueba) -> dict[str, Any]:
    """La plantilla activa que ve el usuario."""
    respuesta = cliente.get(
        "/api/v1/plantillas/activa",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )
    assert respuesta.status_code == 200, respuesta.text
    datos = dict(respuesta.json()["data"])
    assert set(datos) == {"plantilla_id", "version", "instruccion", "esquema"}
    return datos


def _riesgo(clave: str = "r-1", paginas: list[int] | None = None, **cambios: Any) -> dict[str, Any]:
    """Un riesgo que cumple el contrato del resultado."""
    riesgo: dict[str, Any] = {
        "clave": clave,
        "titulo": "Manejo de credenciales sin cifrar",
        "descripcion": "Las credenciales aparecen en texto plano en la seccion 4.2.",
        "datos": {},
        "evidencia": {"paginas": paginas or [2], "cita": "Las claves en texto plano."},
        "confianza": "alta",
    }
    riesgo.update(cambios)
    return riesgo


def _bloques() -> list[dict[str, Any]]:
    """Los dos bloques del troceado por defecto, en la forma del navegador."""
    return [
        {
            "indice": 0,
            "paginaInicio": 1,
            "paginaFin": 3,
            "texto": "El texto del primer bloque.",
            "resumen": "El primer bloque habla de accesos.",
            "riesgos": [_riesgo("r-1", [2])],
        },
        {
            "indice": 1,
            "paginaInicio": 3,
            "paginaFin": 5,
            "texto": "El texto del segundo bloque.",
            "resumen": "El segundo bloque cierra el documento.",
            "riesgos": [],
        },
    ]


def _bloques_de_la_peticion() -> list[dict[str, Any]]:
    """Los mismos bloques en la forma que viaja en la peticion HTTP.

    Es la que usa el cliente: la lista se llama `resumenes` y sus claves van
    en snake_case.
    """
    return [
        {
            "indice": 0,
            "pagina_inicio": 1,
            "pagina_fin": 3,
            "resumen": "El primer bloque habla de accesos.",
            "riesgos": [_riesgo("r-1", [2])],
        },
        {
            "indice": 1,
            "pagina_inicio": 3,
            "pagina_fin": 5,
            "resumen": "El segundo bloque cierra el documento.",
            "riesgos": [],
        },
    ]


def _analisis(plantilla: dict[str, Any], **cambios: Any) -> dict[str, Any]:
    """El resultado del navegador, con los nombres que produce."""
    cuerpo: dict[str, Any] = {
        "plantillaId": plantilla["plantilla_id"],
        "plantillaVersion": plantilla["version"],
        "resumenEjecutivo": "El documento expone credenciales en texto plano.",
        "riesgos": [_riesgo()],
        "bloques": _bloques(),
    }
    cuerpo.update(cambios)
    return cuerpo


def _analisis_de_la_peticion(plantilla: dict[str, Any], **cambios: Any) -> dict[str, Any]:
    """El resultado del navegador en la forma que viaja en la peticion HTTP."""
    cuerpo: dict[str, Any] = {
        "plantilla_id": plantilla["plantilla_id"],
        "plantilla_version": plantilla["version"],
        "total_bloques": 2,
        "resumen_ejecutivo": "El documento expone credenciales en texto plano.",
        "riesgos": [_riesgo()],
        "resumenes": _bloques_de_la_peticion(),
    }
    cuerpo.update(cambios)
    return cuerpo


def _enviar(
    cliente: TestClient,
    usuario: UsuarioDePrueba,
    documento_id: str,
    cuerpo: dict[str, Any],
):
    return cliente.post(
        f"/api/v1/documentos/{documento_id}/analisis",
        json=cuerpo,
        headers={"Authorization": f"Bearer {usuario.token}"},
    )


def _nada_persistido(admin: AdministracionSupabase, documento_id: str) -> None:
    """Ni analisis, ni bloques, ni documento completado."""
    assert admin.filas("analisis_documentos", {"documento_id": f"eq.{documento_id}"}) == []
    assert admin.filas("bloques", {"documento_id": f"eq.{documento_id}"}) == []
    documento = admin.filas("documentos", {"id": f"eq.{documento_id}", "select": "estado"})[0]
    assert documento["estado"] == "en_proceso"


def test_la_plantilla_activa_se_consulta(
    cliente: TestClient,
    usuario_de_prueba,
) -> None:
    """HU-07 7.3: el navegador pide la plantilla antes de analizar."""
    usuario = usuario_de_prueba()

    respuesta = cliente.get(
        "/api/v1/plantillas/activa",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()["data"]
    assert datos["version"] >= 1
    assert datos["instruccion"]
    assert datos["esquema"]["type"] == "object"


def test_un_analisis_valido_se_persiste_completo(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """CA-08: documento, bloques y analisis se escriben juntos."""
    usuario = usuario_de_prueba()
    plantilla = _plantilla(cliente, usuario)
    documento_id = _registrar(cliente, usuario)

    respuesta = _enviar(cliente, usuario, documento_id, _analisis(plantilla))

    assert respuesta.status_code == 201, respuesta.text
    datos = respuesta.json()["data"]
    assert datos["documento_id"] == documento_id
    assert datos["resumen_ejecutivo"].startswith("El documento expone")
    assert datos["total_bloques"] == 2

    documento = admin.filas("documentos", {"id": f"eq.{documento_id}", "select": "estado"})[0]
    assert documento["estado"] == "completado"

    bloques = admin.filas(
        "bloques",
        {"documento_id": f"eq.{documento_id}", "select": "indice,pagina_inicio,pagina_fin,resumen"},
    )
    assert len(bloques) == 2
    assert [(b["indice"], b["pagina_inicio"], b["pagina_fin"]) for b in bloques] == [
        (0, 1, 3),
        (1, 3, 5),
    ]

    analisis = admin.filas(
        "analisis_documentos",
        {"documento_id": f"eq.{documento_id}", "select": "*"},
    )[0]
    assert analisis["resumen_ejecutivo"].startswith("El documento expone")
    assert analisis["total_bloques"] == 2
    assert analisis["plantilla_id"] == plantilla["plantilla_id"]
    assert analisis["plantilla_version"] == plantilla["version"]
    assert len(analisis["riesgos"]) == 1
    assert analisis["riesgos"][0]["clave"] == "r-1"


def test_se_puede_analizar_con_otra_plantilla_activa_de_la_organizacion(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """La seleccion puede ser otra activa, sin cambiarla para toda la organizacion."""
    usuario = usuario_de_prueba()
    activa = _plantilla(cliente, usuario)
    plantilla_id = str(uuid4())
    admin.insertar(
        "plantillas_extraccion",
        {
            "id": plantilla_id,
            "organizacion_id": usuario.organizacion_id,
            "nombre": f"Plantilla de prueba {plantilla_id[:8]}",
            "version": 1,
            "instruccion": activa["instruccion"],
            "esquema": activa["esquema"],
            "activa": True,
        },
    )
    documento_id = _registrar(cliente, usuario)
    elegida = {**activa, "plantilla_id": plantilla_id}

    try:
        respuesta = _enviar(cliente, usuario, documento_id, _analisis(elegida))

        assert respuesta.status_code == 201, respuesta.text
        guardado = admin.filas(
            "analisis_documentos",
            {
                "documento_id": f"eq.{documento_id}",
                "select": "plantilla_id,plantilla_version",
            },
        )
        assert guardado == [{"plantilla_id": plantilla_id, "plantilla_version": 1}]
    finally:
        admin.borrar("documentos", {"id": f"eq.{documento_id}"})
        admin.borrar("plantillas_extraccion", {"id": f"eq.{plantilla_id}"})


def test_el_resultado_se_persiste_tambien_con_la_forma_de_la_peticion(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """El cliente manda la lista de bloques como `resumenes`, en snake_case.

    Es la forma que viaja en la peticion HTTP: el backend tiene que
    entenderla igual que la de `ResultadoAnalisis`.
    """
    usuario = usuario_de_prueba()
    plantilla = _plantilla(cliente, usuario)
    documento_id = _registrar(cliente, usuario)

    respuesta = _enviar(cliente, usuario, documento_id, _analisis_de_la_peticion(plantilla))

    assert respuesta.status_code == 201, respuesta.text
    bloques = admin.filas(
        "bloques",
        {"documento_id": f"eq.{documento_id}", "select": "indice,pagina_inicio,pagina_fin"},
    )
    assert [(b["indice"], b["pagina_inicio"], b["pagina_fin"]) for b in bloques] == [
        (0, 1, 3),
        (1, 3, 5),
    ]


def test_el_analisis_cierra_el_trabajo_si_existe(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """ADR-29 y ADR-47: el paso 6 cierra tambien el trabajo."""
    usuario = usuario_de_prueba()
    plantilla = _plantilla(cliente, usuario)
    documento_id = _registrar(cliente, usuario)
    trabajo = admin.insertar(
        "trabajos",
        {
            "documento_id": documento_id,
            "usuario_id": usuario.id,
            "tipo": "analisis",
            "estado": "en_proceso",
            "progreso": 50,
            "paso_actual": "reduciendo",
            "modo": "navegador_local",
            "iniciado_en": "2026-01-01T00:00:00Z",
        },
    )

    respuesta = _enviar(cliente, usuario, documento_id, _analisis(plantilla))

    assert respuesta.status_code == 201, respuesta.text
    fila = admin.filas("trabajos", {"id": f"eq.{trabajo['id']}", "select": "*"})[0]
    assert fila["estado"] == "completado"
    assert fila["progreso"] == 100
    assert fila["finalizado_en"] is not None
    assert fila["duracion_ms"] is not None


@pytest.mark.parametrize(
    ("nombre", "cambios", "codigo"),
    [
        (
            "clave_repetida",
            {"riesgos": [_riesgo("r-1"), _riesgo("r-1")]},
            "riesgo_analisis_invalido",
        ),
        (
            "evidencia_fuera_de_rango",
            {"riesgos": [_riesgo("r-1", [9])]},
            "riesgo_analisis_invalido",
        ),
        ("bloques_de_menos", {"bloques": _bloques()[:1]}, "bloques_analisis_invalidos"),
        (
            "rangos_incoherentes",
            {"bloques": [{**_bloques()[0], "paginaInicio": 2}]},
            "bloques_analisis_invalidos",
        ),
        (
            "confianza_invalida",
            {"riesgos": [_riesgo(confianza="altisima")]},
            "riesgo_analisis_invalido",
        ),
        (
            "esquema_de_la_plantilla_incumplido",
            {"riesgos": [_riesgo(datos={"campo_inventado": "x"})]},
            "esquema_analisis_invalido",
        ),
        (
            "plantilla_que_no_es_la_activa",
            {"plantillaId": "00000000-0000-4000-8000-000000000009"},
            "plantilla_no_activa",
        ),
        (
            "version_distinta",
            {"plantillaVersion": 99},
            "plantilla_no_activa",
        ),
    ],
    ids=[
        "clave_repetida",
        "evidencia_fuera_de_rango",
        "bloques_de_menos",
        "rangos_incoherentes",
        "confianza_invalida",
        "esquema_de_la_plantilla_incumplido",
        "plantilla_que_no_es_la_activa",
        "version_distinta",
    ],
)
def test_un_analisis_invalido_no_persiste_nada(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
    nombre: str,
    cambios: dict[str, Any],
    codigo: str,
) -> None:
    """CA-04, CA-05 y CA-13: 422 y ni una fila."""
    usuario = usuario_de_prueba()
    plantilla = _plantilla(cliente, usuario)
    documento_id = _registrar(cliente, usuario)

    respuesta = _enviar(cliente, usuario, documento_id, _analisis(plantilla, **cambios))

    assert respuesta.status_code == 422, f"{nombre}: {respuesta.text}"
    assert respuesta.json()["success"] is False
    # Cada fallo tiene su codigo: asi se sabe que se rechazo por lo que se
    # queria probar, y no por otra regla.
    assert respuesta.json()["errors"][0]["codigo"] == codigo, nombre
    _nada_persistido(admin, documento_id)


def test_el_documento_de_otro_usuario_no_se_analiza(
    cliente: TestClient,
    usuario_de_prueba,
) -> None:
    """CA-05: el analisis es del dueno del documento."""
    propietario = usuario_de_prueba()
    otro = usuario_de_prueba()
    plantilla = _plantilla(cliente, propietario)
    documento_id = _registrar(cliente, propietario)

    respuesta = _enviar(cliente, otro, documento_id, _analisis(plantilla))

    assert respuesta.status_code == 404, respuesta.text


def test_sin_permiso_no_se_analiza(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """CA-09: sin `documentos.analizar` no hay analisis."""
    propietario = usuario_de_prueba()
    lector = usuario_de_prueba(rol="auditor", organizacion_id=propietario.organizacion_id)
    plantilla = _plantilla(cliente, propietario)
    documento_id = _registrar(cliente, propietario)

    respuesta = _enviar(cliente, lector, documento_id, _analisis(plantilla))

    assert respuesta.status_code == 403, respuesta.text
    _nada_persistido(admin, documento_id)
