"""Consulta de resultados: listado, detalle, analisis y bloques (HU-09)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from .conftest import AdministracionSupabase, UsuarioDePrueba

pytestmark = pytest.mark.integration


def _registrar(cliente: TestClient, usuario: UsuarioDePrueba, **cambios: object):
    cuerpo: dict[str, object] = {
        "nombre_archivo": "informe.pdf",
        "hash_sha256": uuid.uuid4().hex * 2,
        "total_paginas": 3,
        "tamano_bytes": 256,
        "tipo_mime": "application/pdf",
        "servicio": "Example service",
        "version_servicio": "1.0",
        "nombre_evaluacion": "Example report",
        "owner_defecto_nombre": "Test Owner",
        "owner_defecto_email": "owner@example.com",
    }
    cuerpo.update(cambios)
    return cliente.post(
        "/api/v1/documentos",
        json=cuerpo,
        headers={"Authorization": f"Bearer {usuario.token}"},
    )


def _listar(cliente: TestClient, usuario: UsuarioDePrueba, **consulta: object):
    parametros = {clave: str(valor) for clave, valor in consulta.items()}
    return cliente.get(
        "/api/v1/documentos",
        params=parametros,
        headers={"Authorization": f"Bearer {usuario.token}"},
    )


def test_el_listado_devuelve_los_documentos_y_los_metadatos_de_pagina(
    cliente: TestClient,
    usuario_de_prueba,
) -> None:
    """CA-03: la pagina trae los metadatos que la UI necesita."""
    usuario = usuario_de_prueba()
    assert _registrar(cliente, usuario).status_code == 201
    assert _registrar(cliente, usuario, nombre_archivo="otro.pdf").status_code == 201

    respuesta = _listar(cliente, usuario)

    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["success"] is True
    assert cuerpo["page"] == 1
    assert cuerpo["size"] == 20
    assert cuerpo["total"] >= 2
    assert cuerpo["totalPages"] >= 1
    assert cuerpo["hasNext"] is False
    assert cuerpo["hasPrevious"] is False
    assert len(cuerpo["data"]["documentos"]) >= 2


def test_la_paginacion_se_recorta_y_no_se_rechaza(
    cliente: TestClient,
    usuario_de_prueba,
) -> None:
    """SP-05, SP-06 y SP-07: los parametros fuera de rango se recortan."""
    usuario = usuario_de_prueba()

    respuesta = _listar(cliente, usuario, page=0, size=500)

    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["page"] == 1
    assert cuerpo["size"] == 100

    vacio = _listar(cliente, usuario, page=999, size=10)
    assert vacio.status_code == 200, vacio.text
    assert vacio.json()["data"]["documentos"] == []
    assert vacio.json()["totalPages"] == 0
    assert vacio.json()["hasNext"] is False


def test_el_listado_no_expone_la_ruta_del_bucket(
    cliente: TestClient,
    usuario_de_prueba,
) -> None:
    """CA-14: la ruta en el bucket privado no sale de la API."""
    usuario = usuario_de_prueba()
    assert _registrar(cliente, usuario).status_code == 201

    respuesta = _listar(cliente, usuario)

    assert respuesta.status_code == 200, respuesta.text
    assert "ruta_archivo" not in respuesta.text
    assert "hash_sha256" not in respuesta.text


def test_un_documento_personal_sin_organizacion_se_lista(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """La columna organizacion_id es nullable aun para miembros de una organizacion."""
    usuario = usuario_de_prueba()
    admin.insertar(
        "documentos",
        {
            "usuario_id": usuario.id,
            "organizacion_id": None,
            "nombre_archivo": "personal.pdf",
            "hash_sha256": uuid.uuid4().hex * 2,
            "total_paginas": 1,
            "tamano_bytes": 128,
            "modo_procesamiento": "navegador_local",
            "estado": "completado",
        },
    )

    respuesta = _listar(cliente, usuario)

    assert respuesta.status_code == 200, respuesta.text
    assert [
        documento["nombre_archivo"] for documento in respuesta.json()["data"]["documentos"]
    ] == ["personal.pdf"]


def test_un_analista_sin_ver_todos_que_pide_organizacion_ve_solo_lo_propio(
    cliente: TestClient,
    usuario_de_prueba,
) -> None:
    """SP-04: sin permiso, el filtro de organizacion no amplía la consulta."""
    usuario = usuario_de_prueba()
    companero = usuario_de_prueba(organizacion_id=usuario.organizacion_id)
    propio = _registrar(cliente, usuario, nombre_archivo="propio.pdf")
    ajeno = _registrar(cliente, companero, nombre_archivo="companero.pdf")
    assert propio.status_code == 201, propio.text
    assert ajeno.status_code == 201, ajeno.text

    respuesta = _listar(cliente, usuario, filtro_ambito="organizacion")

    assert respuesta.status_code == 200, respuesta.text
    documentos = respuesta.json()["data"]["documentos"]
    assert [documento["nombre_archivo"] for documento in documentos] == ["propio.pdf"]


def test_el_detalle_muestra_el_avance_del_trabajo(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """CA-10: el detalle incluye el progreso y el paso actual del trabajo."""
    usuario = usuario_de_prueba()
    registro = _registrar(cliente, usuario)
    documento_id = registro.json()["data"]["documento_id"]
    admin.insertar(
        "trabajos",
        {
            "documento_id": documento_id,
            "usuario_id": usuario.id,
            "tipo": "analisis",
            "estado": "en_proceso",
            "progreso": 40,
            "paso_actual": "Analizando bloque 7 de 34",
            "modo": "navegador_local",
        },
    )

    respuesta = cliente.get(
        f"/api/v1/documentos/{documento_id}",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )

    assert respuesta.status_code == 200, respuesta.text
    trabajo = respuesta.json()["data"]["trabajo"]
    assert trabajo["progreso"] == 40
    assert trabajo["paso_actual"] == "Analizando bloque 7 de 34"


def test_el_filtro_por_estado_recorta_el_listado(
    cliente: TestClient,
    usuario_de_prueba,
) -> None:
    usuario = usuario_de_prueba()
    assert _registrar(cliente, usuario).status_code == 201

    respuesta = _listar(cliente, usuario, filtro_estado="completado")

    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["data"]["documentos"] == []


def test_un_documento_de_otra_organizacion_es_404(
    cliente: TestClient,
    usuario_de_prueba,
) -> None:
    """SP-02: la respuesta no confirma que ese identificador exista."""
    usuario = usuario_de_prueba()
    otro_usuario = usuario_de_prueba()
    registro = _registrar(cliente, otro_usuario)
    otro_id = registro.json()["data"]["documento_id"]

    detalle = cliente.get(
        f"/api/v1/documentos/{otro_id}",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )

    assert detalle.status_code == 404, detalle.text


def test_sin_documentos_ver_es_403(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """SP-03: la ausencia de permiso se deniega."""
    usuario = usuario_de_prueba()
    admin.borrar("rol_permisos", {"rol": "eq.analista", "permiso": "eq.documentos.ver"})
    try:
        respuesta = _listar(cliente, usuario)

        assert respuesta.status_code == 403, respuesta.text
        assert respuesta.json()["errors"][0]["codigo"] == "prohibido"
    finally:
        admin.insertar("rol_permisos", {"rol": "analista", "permiso": "documentos.ver"})


def test_sin_documentos_ver_el_detalle_se_deniega_antes_de_consultar(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """CA-02: sin permiso de lectura, el detalle responde 403 aunque exista."""
    usuario = usuario_de_prueba()
    registro = _registrar(cliente, usuario)
    documento_id = registro.json()["data"]["documento_id"]
    admin.borrar("rol_permisos", {"rol": "eq.analista", "permiso": "eq.documentos.ver"})
    try:
        respuesta = cliente.get(
            f"/api/v1/documentos/{documento_id}",
            headers={"Authorization": f"Bearer {usuario.token}"},
        )

        assert respuesta.status_code == 403, respuesta.text
        assert respuesta.json()["errors"][0]["codigo"] == "prohibido"
    finally:
        admin.insertar("rol_permisos", {"rol": "analista", "permiso": "documentos.ver"})


def test_el_analisis_de_un_documento_sin_analisis_es_404(
    cliente: TestClient,
    usuario_de_prueba,
) -> None:
    """SP-11: nunca un analisis vacio."""
    usuario = usuario_de_prueba()
    registro = _registrar(cliente, usuario)
    documento_id = registro.json()["data"]["documento_id"]

    respuesta = cliente.get(
        f"/api/v1/documentos/{documento_id}/analisis",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )

    assert respuesta.status_code == 404, respuesta.text


def test_el_analisis_se_consulta_y_no_expone_la_ruta_del_bucket(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """El analisis sale por el DTO: el envoltorio es nuestro y `datos` es de la plantilla."""
    usuario = usuario_de_prueba()
    registro = _registrar(cliente, usuario)
    documento_id = registro.json()["data"]["documento_id"]
    admin.insertar(
        "analisis_documentos",
        {
            "documento_id": documento_id,
            "usuario_id": str(usuario.id),
            "plantilla_id": None,
            "plantilla_version": 1,
            "modelo": "prueba",
            "total_bloques": 1,
            "resumen_ejecutivo": "Resumen ejecutivo de prueba.",
            "riesgos": [
                {
                    "clave": "r-1",
                    "titulo": "Hallazgo",
                    "descripcion": "Descripcion verificable.",
                    "datos": {"categoria": "operativo"},
                    "evidencia": {"paginas": [1], "cita": "Cita literal"},
                    "confianza": "alta",
                    "usuario_id": str(usuario.id),
                    "hash_sha256": "no-debe-salir",
                    "ruta_archivo": "organizaciones/privado/documento.pdf",
                }
            ],
            "resumenes": [{"indice": 0, "paginas": "1-3", "resumen": "Resumen del bloque."}],
        },
    )

    respuesta = cliente.get(
        f"/api/v1/documentos/{documento_id}/analisis",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )

    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()["data"]
    assert datos["total_bloques"] == 1
    assert datos["resumen_ejecutivo"] == "Resumen ejecutivo de prueba."
    assert datos["riesgos"][0]["clave"] == "r-1"
    assert datos["resumenes"][0]["paginas"] == "1-3"
    assert "ruta_archivo" not in respuesta.text
    assert "usuario_id" not in respuesta.text


def test_los_bloques_dicen_de_que_pagina_salio_cada_dato(
    cliente: TestClient,
    usuario_de_prueba,
    admin: AdministracionSupabase,
) -> None:
    """CA-09: el detalle por bloque dice de que pagina salio cada dato."""
    usuario = usuario_de_prueba()
    registro = _registrar(cliente, usuario)
    documento_id = registro.json()["data"]["documento_id"]
    for indice, (inicio, fin) in enumerate(((1, 3), (3, 5))):
        admin.insertar(
            "bloques",
            {
                "documento_id": documento_id,
                "usuario_id": str(usuario.id),
                "indice": indice,
                "pagina_inicio": inicio,
                "pagina_fin": fin,
                "resumen": f"Resumen del bloque {indice}.",
                "datos_estructurados": [],
            },
        )

    respuesta = cliente.get(
        f"/api/v1/documentos/{documento_id}/bloques",
        headers={"Authorization": f"Bearer {usuario.token}"},
    )

    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["total"] == 2
    bloques = cuerpo["data"]["bloques"]
    assert [bloque["paginas"] for bloque in bloques] == ["1-3", "3-5"]
    assert bloques[0]["resumen"] == "Resumen del bloque 0."
