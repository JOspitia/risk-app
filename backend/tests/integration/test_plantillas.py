"""La gestion de plantillas contra Supabase local (HU-11, T6).

Estas pruebas recorren HTTP, los casos de uso, las RPC de versionado y RLS
reales. La llave de servicio se limita a preparar y limpiar datos.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from .conftest import AdministracionSupabase, UsuarioDePrueba

pytestmark = pytest.mark.integration

RUTA = "/api/v1/plantillas"
ESQUEMA = {
    "type": "object",
    "properties": {"campo": {"type": ["string", "null"]}},
    "required": [],
    "additionalProperties": False,
}


def _headers(usuario: UsuarioDePrueba) -> dict[str, str]:
    return {"Authorization": f"Bearer {usuario.token}"}


def _payload(nombre: str = "Plantilla de prueba", **cambios: Any) -> dict[str, Any]:
    return {
        "nombre": nombre,
        "instruccion": "Extrae los campos presentes sin inventar datos.",
        "esquema": ESQUEMA,
        **cambios,
    }


@pytest.fixture
def plantillas_de_prueba(admin: AdministracionSupabase) -> Iterator[Callable[[str], None]]:
    """Borra las plantillas creadas antes de que se limpie el usuario."""
    ids: list[str] = []

    def registrar(plantilla_id: str) -> None:
        ids.append(plantilla_id)

    yield registrar

    for plantilla_id in ids:
        admin.borrar("plantillas_extraccion", {"id": f"eq.{plantilla_id}"})


def _crear(
    cliente: TestClient,
    usuario: UsuarioDePrueba,
    registrar: Callable[[str], None],
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    respuesta = cliente.post(RUTA, headers=_headers(usuario), json=payload or _payload())
    assert respuesta.status_code == 201, respuesta.text
    recurso = dict(respuesta.json()["data"])
    registrar(recurso["plantilla_id"])
    return recurso


def test_crear_ignora_version_activa_y_organizacion_del_cliente(
    cliente: TestClient,
    usuario_de_prueba: Callable[..., UsuarioDePrueba],
    plantillas_de_prueba: Callable[[str], None],
) -> None:
    usuario = usuario_de_prueba(rol="admin")
    payload = _payload(
        version=99,
        activa=False,
        organizacion_id=str(uuid.uuid4()),
    )

    creada = _crear(cliente, usuario, plantillas_de_prueba, payload)

    assert creada["version"] == 1
    assert creada["activa"] is True
    assert creada["organizacion_id"] == usuario.organizacion_id
    assert creada["es_del_sistema"] is False


def test_editar_crea_version_inmutable_y_una_sola_activa(
    cliente: TestClient,
    usuario_de_prueba: Callable[..., UsuarioDePrueba],
    admin: AdministracionSupabase,
    plantillas_de_prueba: Callable[[str], None],
) -> None:
    usuario = usuario_de_prueba(rol="admin")
    original = _crear(cliente, usuario, plantillas_de_prueba)
    anterior = admin.filas(
        "plantillas_extraccion",
        {
            "id": f"eq.{original['plantilla_id']}",
            "select": "version,activa,instruccion,esquema",
        },
    )[0]

    respuesta = cliente.put(
        f"{RUTA}/{original['plantilla_id']}",
        headers=_headers(usuario),
        json=_payload("Nombre que debe ignorarse", activa=False),
    )

    assert respuesta.status_code == 200, respuesta.text
    versionada = respuesta.json()["data"]
    plantillas_de_prueba(versionada["plantilla_id"])
    assert versionada["version"] == 2
    assert versionada["nombre"] == original["nombre"]
    filas = admin.filas(
        "plantillas_extraccion",
        {
            "organizacion_id": f"eq.{usuario.organizacion_id}",
            "nombre": f"eq.{original['nombre']}",
            "select": "version,activa,instruccion,esquema",
        },
    )
    assert sorted(fila["version"] for fila in filas) == [1, 2]
    assert sum(fila["activa"] for fila in filas) == 1
    fila_v1 = next(fila for fila in filas if fila["version"] == 1)
    assert fila_v1 == {**anterior, "activa": False}


def test_error_de_esquema_no_guarda_y_nombra_construccion(
    cliente: TestClient,
    usuario_de_prueba: Callable[..., UsuarioDePrueba],
    admin: AdministracionSupabase,
) -> None:
    usuario = usuario_de_prueba(rol="admin")
    nombre = f"Esquema invalido {uuid.uuid4().hex[:8]}"
    respuesta = cliente.post(
        RUTA,
        headers=_headers(usuario),
        json=_payload(nombre, esquema={"type": "object", "oneOf": []}),
    )

    assert respuesta.status_code == 422, respuesta.text
    assert "oneOf" in respuesta.json()["errors"][0]["detalle"]
    assert (
        admin.filas(
            "plantillas_extraccion",
            {
                "organizacion_id": f"eq.{usuario.organizacion_id}",
                "nombre": f"eq.{nombre}",
                "select": "id",
            },
        )
        == []
    )


def test_usuario_sin_permiso_no_puede_crear_plantillas(
    cliente: TestClient,
    usuario_de_prueba: Callable[..., UsuarioDePrueba],
    admin: AdministracionSupabase,
) -> None:
    usuario = usuario_de_prueba(rol="analista")
    nombre = f"Sin permiso {uuid.uuid4().hex[:8]}"

    respuesta = cliente.post(RUTA, headers=_headers(usuario), json=_payload(nombre))

    assert respuesta.status_code == 403, respuesta.text
    assert (
        admin.filas(
            "plantillas_extraccion",
            {
                "organizacion_id": f"eq.{usuario.organizacion_id}",
                "nombre": f"eq.{nombre}",
                "select": "id",
            },
        )
        == []
    )


def test_nombre_duplicado_en_la_organizacion_responde_409(
    cliente: TestClient,
    usuario_de_prueba: Callable[..., UsuarioDePrueba],
    plantillas_de_prueba: Callable[[str], None],
) -> None:
    usuario = usuario_de_prueba(rol="admin")
    nombre = f"Nombre duplicado {uuid.uuid4().hex[:8]}"
    _crear(cliente, usuario, plantillas_de_prueba, _payload(nombre))

    respuesta = cliente.post(RUTA, headers=_headers(usuario), json=_payload(nombre))

    assert respuesta.status_code == 409, respuesta.text
    assert respuesta.json()["errors"][0]["codigo"] == "plantilla_duplicada"


def test_plantilla_de_otra_organizacion_es_404(
    cliente: TestClient,
    usuario_de_prueba: Callable[..., UsuarioDePrueba],
    plantillas_de_prueba: Callable[[str], None],
) -> None:
    propietaria = usuario_de_prueba(rol="admin")
    ajena = usuario_de_prueba(rol="admin")
    creada = _crear(cliente, propietaria, plantillas_de_prueba)

    respuesta = cliente.get(
        f"{RUTA}/{creada['plantilla_id']}",
        headers=_headers(ajena),
    )

    assert respuesta.status_code == 404, respuesta.text
    assert respuesta.json()["errors"][0]["codigo"] == "no_encontrado"


def test_plantilla_del_sistema_no_se_puede_editar(
    cliente: TestClient,
    usuario_de_prueba: Callable[..., UsuarioDePrueba],
    admin: AdministracionSupabase,
) -> None:
    usuario = usuario_de_prueba(rol="admin")
    semilla = admin.filas(
        "plantillas_extraccion",
        {
            "organizacion_id": "is.null",
            "nombre": "eq.Generica v1",
            "select": "id",
        },
    )[0]

    respuesta = cliente.put(
        f"{RUTA}/{semilla['id']}",
        headers=_headers(usuario),
        json=_payload(),
    )

    assert respuesta.status_code == 403, respuesta.text


def test_desactivar_version_y_consultar_activa_falla_con_mensaje(
    cliente: TestClient,
    usuario_de_prueba: Callable[..., UsuarioDePrueba],
    plantillas_de_prueba: Callable[[str], None],
) -> None:
    usuario = usuario_de_prueba(rol="admin")
    creada = _crear(cliente, usuario, plantillas_de_prueba)

    respuesta = cliente.put(
        f"{RUTA}/{creada['plantilla_id']}/versiones/1/desactivar",
        headers=_headers(usuario),
    )
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["data"]["activa"] is False

    activa = cliente.get(f"{RUTA}/activa", headers=_headers(usuario))
    assert activa.status_code == 422, activa.text
    assert activa.json()["errors"][0]["codigo"] == "plantilla_sin_version_activa"


def test_lista_incluye_plantilla_semilla_activa(
    cliente: TestClient,
    usuario_de_prueba: Callable[..., UsuarioDePrueba],
) -> None:
    usuario = usuario_de_prueba(rol="analista")

    respuesta = cliente.get(RUTA, headers=_headers(usuario))

    assert respuesta.status_code == 200, respuesta.text
    semilla = next(
        plantilla
        for plantilla in respuesta.json()["data"]
        if plantilla["nombre"] == "Generica v1" and plantilla["es_del_sistema"]
    )
    assert semilla["version"] == 1
    assert semilla["activa"] is True


def test_opciones_de_filtro_omiten_plantillas_sin_analisis(
    cliente: TestClient,
    usuario_de_prueba: Callable[..., UsuarioDePrueba],
    plantillas_de_prueba: Callable[[str], None],
) -> None:
    usuario = usuario_de_prueba(rol="admin")
    creada = _crear(cliente, usuario, plantillas_de_prueba, _payload("Filtro de prueba"))

    respuesta = cliente.get(f"{RUTA}/opciones-filtro", headers=_headers(usuario))

    assert respuesta.status_code == 200, respuesta.text
    assert all(item["plantilla_id"] != creada["plantilla_id"] for item in respuesta.json()["data"])
