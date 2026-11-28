"""Pruebas de la gestion del catalogo de roles contra el Supabase local.

La escritura del catalogo son funciones RPC de Postgres (migracion 015): son
`security definer` y por eso comprueban el permiso en su propio cuerpo. Un
mock de repositorio no probaria ni el ACL ni el error que la base devuelve:
estas pruebas van contra la base de verdad.

Lo que se comprueba:

1. El catalogo se lee con los roles y sus permisos (capacidad 6, seccion
   7.3 de la HU-02).
2. Un rol se crea, se modifica y se elimina, y el cambio se ve en la
   matriz.
3. Una clave que ya existe es 409 (SP-07).
4. Un rol del sistema no se toca: 422 (CA-09, SP-05, SP-06).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from .conftest import UsuarioDePrueba

pytestmark = pytest.mark.integration

RUTA_CATALOGO = "/api/v1/roles"


def _autorizado(token: str) -> dict[str, str]:
    """Las cabeceras de una peticion autenticada."""
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def administrador(usuario_de_prueba: Callable[..., UsuarioDePrueba]) -> UsuarioDePrueba:
    """Un usuario con `usuarios.gestionar`: administra el catalogo."""
    return usuario_de_prueba(rol="admin")


@pytest.fixture
def clave_rol(
    cliente: TestClient,
    administrador: UsuarioDePrueba,
) -> Iterator[str]:
    """La clave de un rol de prueba. El rol se borra al terminar.

    El borrado lo hace la API, que es la unica via de escritura del
    catalogo: por eso la prueba tambien deja el catalogo como lo encontro.
    """
    clave = f"rol_prueba_{uuid.uuid4().hex[:8]}"
    yield clave
    cliente.delete(f"{RUTA_CATALOGO}/{clave}", headers=_autorizado(administrador.token))


class TestConsultaDelCatalogo:
    """La pantalla de administracion: el catalogo y los permisos."""

    def test_el_catalogo_devuelve_los_roles_y_los_permisos_efectivos(
        self,
        cliente: TestClient,
        administrador: UsuarioDePrueba,
    ) -> None:
        """El catalogo, con los permisos que el usuario tiene de verdad."""
        respuesta = cliente.get(RUTA_CATALOGO, headers=_autorizado(administrador.token))

        assert respuesta.status_code == 200
        cuerpo = respuesta.json()["data"]
        roles = {rol["clave"]: rol for rol in cuerpo["roles"]}

        assert "admin" in roles
        assert roles["admin"]["is_system"] is True
        assert "usuarios.gestionar" in roles["admin"]["permisos"]
        assert "usuarios.gestionar" in cuerpo["permisos_efectivos"]


class TestEscrituraDelCatalogo:
    """Crear, modificar y eliminar un rol."""

    def test_crear_un_rol_lo_anade_al_catalogo_y_a_la_matriz(
        self,
        cliente: TestClient,
        administrador: UsuarioDePrueba,
        clave_rol: str,
    ) -> None:
        """El rol nuevo existe, y sus permisos estan en la matriz."""
        respuesta = cliente.post(
            RUTA_CATALOGO,
            json={
                "clave": clave_rol,
                "nombre": "Rol de prueba",
                "permisos": ["plantillas.editar"],
            },
            headers=_autorizado(administrador.token),
        )

        assert respuesta.status_code == 201
        assert respuesta.json()["data"]["permisos"] == ["plantillas.editar"]

        catalogo = cliente.get(RUTA_CATALOGO, headers=_autorizado(administrador.token)).json()
        roles = {rol["clave"]: rol for rol in catalogo["data"]["roles"]}
        assert roles[clave_rol]["permisos"] == ["plantillas.editar"]

    def test_crear_un_rol_con_clave_duplicada_es_409(
        self,
        cliente: TestClient,
        administrador: UsuarioDePrueba,
        clave_rol: str,
    ) -> None:
        """SP-07: una clave que ya existe es un conflicto."""
        cuerpo = {"clave": clave_rol, "nombre": "Rol de prueba"}
        primero = cliente.post(
            RUTA_CATALOGO,
            json=cuerpo,
            headers=_autorizado(administrador.token),
        )
        assert primero.status_code == 201

        segundo = cliente.post(
            RUTA_CATALOGO,
            json=cuerpo,
            headers=_autorizado(administrador.token),
        )

        assert segundo.status_code == 409
        assert segundo.json()["errors"][0]["codigo"] == "rol_duplicado"

    def test_modificar_un_rol_cambia_su_matriz(
        self,
        cliente: TestClient,
        administrador: UsuarioDePrueba,
        clave_rol: str,
    ) -> None:
        """La modificacion **reemplaza** la matriz, no la fusiona."""
        creado = cliente.post(
            RUTA_CATALOGO,
            json={
                "clave": clave_rol,
                "nombre": "Rol de prueba",
                "permisos": ["plantillas.editar"],
            },
            headers=_autorizado(administrador.token),
        )
        assert creado.status_code == 201

        modificado = cliente.patch(
            f"{RUTA_CATALOGO}/{clave_rol}",
            json={"nombre": "Otro nombre", "permisos": ["documentos.ver"]},
            headers=_autorizado(administrador.token),
        )

        assert modificado.status_code == 200
        assert modificado.json()["data"]["nombre"] == "Otro nombre"
        assert modificado.json()["data"]["permisos"] == ["documentos.ver"]

    def test_eliminar_un_rol_lo_quita_del_catalogo(
        self,
        cliente: TestClient,
        administrador: UsuarioDePrueba,
        clave_rol: str,
    ) -> None:
        """El rol desaparece del catalogo, y con el su matriz."""
        creado = cliente.post(
            RUTA_CATALOGO,
            json={"clave": clave_rol, "nombre": "Rol de prueba"},
            headers=_autorizado(administrador.token),
        )
        assert creado.status_code == 201

        eliminado = cliente.delete(
            f"{RUTA_CATALOGO}/{clave_rol}",
            headers=_autorizado(administrador.token),
        )
        assert eliminado.status_code == 200

        catalogo = cliente.get(RUTA_CATALOGO, headers=_autorizado(administrador.token)).json()
        claves = {rol["clave"] for rol in catalogo["data"]["roles"]}
        assert clave_rol not in claves


class TestRolesDelSistema:
    """CA-09: los roles del sistema son intocables."""

    def test_modificar_un_rol_del_sistema_es_422(
        self,
        cliente: TestClient,
        administrador: UsuarioDePrueba,
    ) -> None:
        """SP-05: ni el nombre ni la matriz de un rol del sistema."""
        respuesta = cliente.patch(
            f"{RUTA_CATALOGO}/admin",
            json={"nombre": "Administrador modificado", "permisos": ["documentos.ver"]},
            headers=_autorizado(administrador.token),
        )

        assert respuesta.status_code == 422
        assert respuesta.json()["errors"][0]["codigo"] == "rol_de_sistema"

    def test_eliminar_un_rol_del_sistema_es_422(
        self,
        cliente: TestClient,
        administrador: UsuarioDePrueba,
    ) -> None:
        """SP-06: un rol del sistema no se elimina."""
        respuesta = cliente.delete(
            f"{RUTA_CATALOGO}/admin",
            headers=_autorizado(administrador.token),
        )

        assert respuesta.status_code == 422
        assert respuesta.json()["errors"][0]["codigo"] == "rol_de_sistema"
