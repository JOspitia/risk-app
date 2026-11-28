"""Pruebas de los permisos efectivos contra el Supabase local.

La resolucion de permisos es SQL: `public.mis_permisos()` lee la matriz
`rol_permisos` a traves del rol que el usuario tiene en
`organizaciones_miembros`. Un mock de repositorio no detectaria ni un error
de politica ni una consulta mal escrita: estas pruebas van contra la base de
verdad.

Lo que se comprueba:

1. Los permisos salen del **rol del usuario**, no de la peticion (CA-06).
2. Un usuario **desactivado** no tiene permisos: 403 en todas (CA-05, SP-03).
3. Un rol que **no concede nada** se resuelve vacio: 403 y **nunca** 500
   (CA-08, SP-04).
4. Un rol **nuevo** en la matriz se resuelve sin desplegar (CA-13).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator, Sequence

import pytest
from fastapi.testclient import TestClient

from .conftest import AdministracionSupabase, UsuarioDePrueba

pytestmark = pytest.mark.integration

RUTA_PERMISOS = "/api/v1/permisos"
RUTA_CATALOGO = "/api/v1/roles"


def _autorizado(token: str) -> dict[str, str]:
    """Las cabeceras de una peticion autenticada."""
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def usuario_con_rol(
    admin: AdministracionSupabase,
    usuario_de_prueba: Callable[..., UsuarioDePrueba],
) -> Iterator[Callable[[Sequence[str]], UsuarioDePrueba]]:
    """Un usuario con un rol **nuevo** en la matriz, con los permisos dados.

    El rol se crea en `roles` y en `rol_permisos`: es el caso de CA-13, un
    permiso que se concede sin desplegar nada.

    Al terminar se borran la membresia, el perfil y el rol: en ese orden,
    porque el perfil y la membresia lo referencian.
    """
    creados: list[tuple[UsuarioDePrueba, str]] = []

    def _crear(permisos: Sequence[str]) -> UsuarioDePrueba:
        clave = f"rol_prueba_{uuid.uuid4().hex[:8]}"
        admin.insertar("roles", {"clave": clave, "nombre": "Rol de prueba"})
        for permiso in permisos:
            admin.insertar("rol_permisos", {"rol": clave, "permiso": permiso})
        usuario = usuario_de_prueba(rol=clave)
        creados.append((usuario, clave))
        return usuario

    yield _crear

    for usuario, clave in creados:
        admin.borrar("organizaciones_miembros", {"usuario_id": f"eq.{usuario.id}"})
        admin.borrar("perfiles", {"id": f"eq.{usuario.id}"})
        admin.borrar("rol_permisos", {"rol": f"eq.{clave}"})
        admin.borrar("roles", {"clave": f"eq.{clave}"})


class TestPermisosDelUsuario:
    """Los permisos efectivos del usuario autenticado."""

    def test_los_permisos_salen_del_rol_del_usuario_y_no_de_la_peticion(
        self,
        cliente: TestClient,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
    ) -> None:
        """CA-06: el rol sale de `organizaciones_miembros`.

        Ni un parametro de la query ni un header cambian el rol: el usuario
        es `analista` y sus permisos son los del `analista`.
        """
        usuario = usuario_de_prueba(rol="analista")

        respuesta = cliente.get(
            f"{RUTA_PERMISOS}?rol=admin",
            headers={**_autorizado(usuario.token), "X-Role": "admin"},
        )

        assert respuesta.status_code == 200
        permisos = respuesta.json()["data"]["permisos"]
        assert "documentos.ver" in permisos
        assert "usuarios.gestionar" not in permisos

    def test_un_usuario_desactivado_recibe_403(
        self,
        cliente: TestClient,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
    ) -> None:
        """CA-05 y SP-03: un usuario desactivado no hace nada.

        Es `admin` y no importa: la desactivacion es una fila mas fuerte que
        el permiso. 403 en todas, y nunca 500.
        """
        desactivado = usuario_de_prueba(rol="admin", activo=False)

        permisos = cliente.get(RUTA_PERMISOS, headers=_autorizado(desactivado.token))
        assert permisos.status_code == 403

        catalogo = cliente.get(RUTA_CATALOGO, headers=_autorizado(desactivado.token))
        assert catalogo.status_code == 403

    def test_un_rol_sin_permisos_se_deniega_y_no_produce_500(
        self,
        cliente: TestClient,
        usuario_con_rol: Callable[[Sequence[str]], UsuarioDePrueba],
    ) -> None:
        """CA-08 y SP-04: un rol que no concede nada se deniega con 403.

        El caso que la HU nombra es un rol **desconocido**. La FK
        `organizaciones_miembros.rol -> roles(clave)` hace que ese rol no se
        pueda guardar: lo que se puede dar es un rol que existe y no tiene
        permisos en la matriz. Para el resolutor es **el mismo caso**: el
        `join` con `rol_permisos` no encuentra filas y el conjunto es vacio.
        Nunca un 500.
        """
        usuario = usuario_con_rol([])

        permisos = cliente.get(RUTA_PERMISOS, headers=_autorizado(usuario.token))
        assert permisos.status_code == 200
        assert permisos.json()["data"]["permisos"] == []

        catalogo = cliente.get(RUTA_CATALOGO, headers=_autorizado(usuario.token))
        assert catalogo.status_code == 403
        assert catalogo.json()["errors"][0]["codigo"] == "prohibido"

    def test_un_rol_nuevo_se_resuelve_sin_desplegar(
        self,
        cliente: TestClient,
        usuario_con_rol: Callable[[Sequence[str]], UsuarioDePrueba],
    ) -> None:
        """CA-13: un rol anadido a la matriz se resuelve sin desplegar.

        El permiso `plantillas.editar` se le concede en la matriz a un rol
        nuevo: el usuario lo tiene sin que haya cambiado ni una linea de
        codigo.
        """
        usuario = usuario_con_rol(["plantillas.editar"])

        respuesta = cliente.get(RUTA_PERMISOS, headers=_autorizado(usuario.token))

        assert respuesta.status_code == 200
        assert respuesta.json()["data"]["permisos"] == ["plantillas.editar"]
