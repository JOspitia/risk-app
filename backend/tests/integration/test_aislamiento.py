"""Pruebas del aislamiento y del orden de las comprobaciones.

El mecanismo de la HU-02 (CA-04, CA-04b, CA-10, CA-11) se valida contra
`perfiles`, que es el recurso con RLS por organizacion que ya existe: los
documentos, que son los que nombra la HU, llegan con HU-06 y HU-09.

Las tres reglas:

1. **El permiso se comprueba antes de la fila**: si falta, la respuesta es
   403 y no se revela nada del recurso (CA-04).
2. **La fila que no aparece es 404**: el recurso de otra organizacion no se
   ve, y la respuesta no confirma que ese identificador exista (CA-04b,
   CA-11).
3. **El permiso decide la accion, no la propiedad**: sin permiso, el usuario
   sigue viendo su propio perfil (CA-10).
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from .conftest import UsuarioDePrueba

pytestmark = pytest.mark.integration

RUTA_PERFIL = "/api/v1/auth/me"
RUTA_MIEMBRO = "/api/v1/usuarios"


def _autorizado(token: str) -> dict[str, str]:
    """Las cabeceras de una peticion autenticada."""
    return {"Authorization": f"Bearer {token}"}


class TestOrdenDeLasComprobaciones:
    """ADR-30: primero el permiso, despues la fila."""

    def test_sin_el_permiso_no_se_ve_el_perfil_de_un_miembro(
        self,
        cliente: TestClient,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
    ) -> None:
        """CA-04: sin `usuarios.gestionar`, 403 y nada del recurso.

        La respuesta no dice ni el nombre ni el correo de la persona: dice
        que falta el permiso.
        """
        analista = usuario_de_prueba(rol="analista")
        miembro = usuario_de_prueba(rol="analista")

        respuesta = cliente.get(
            f"{RUTA_MIEMBRO}/{miembro.id}",
            headers=_autorizado(analista.token),
        )

        assert respuesta.status_code == 403
        assert respuesta.json()["errors"][0]["codigo"] == "prohibido"
        assert respuesta.json()["data"] is None
        assert miembro.correo not in respuesta.text

    def test_sin_permiso_sigue_viendo_su_propio_perfil(
        self,
        cliente: TestClient,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
    ) -> None:
        """CA-10: el permiso decide la accion, no la propiedad.

        El usuario sin `usuarios.gestionar` no ve a los demas, pero su propio
        perfil sigue siendo suyo.
        """
        analista = usuario_de_prueba(rol="analista")

        respuesta = cliente.get(RUTA_PERFIL, headers=_autorizado(analista.token))

        assert respuesta.status_code == 200
        assert respuesta.json()["data"]["id"] == analista.id


class TestAislamientoEntreOrganizaciones:
    """CA-04b y CA-11: el recurso de otra organizacion no se ve."""

    def test_el_perfil_de_otra_organizacion_responde_404(
        self,
        cliente: TestClient,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
    ) -> None:
        """Con permiso, pero sin fila visible: 404.

        El administrador de la organizacion A tiene `usuarios.gestionar`, pero
        el perfil del usuario de la organizacion B no aparece: RLS lo filtra
        y el caso de uso responde 404, sin confirmar que el identificador
        exista.
        """
        administrador = usuario_de_prueba(rol="admin")
        otro = usuario_de_prueba(rol="analista")
        assert otro.organizacion_id != administrador.organizacion_id

        respuesta = cliente.get(
            f"{RUTA_MIEMBRO}/{otro.id}",
            headers=_autorizado(administrador.token),
        )

        assert respuesta.status_code == 404
        assert respuesta.json()["errors"][0]["codigo"] == "no_encontrado"
        assert respuesta.json()["data"] is None
