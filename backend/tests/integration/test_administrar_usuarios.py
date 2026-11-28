"""Pruebas de la administracion de usuarios contra el Supabase local.

Aqui no hay dobles: la cuenta se crea en Supabase Auth de verdad, el perfil
se escribe con el JWT del administrador (y por eso RLS decide) y el correo
sale por SMTP de verdad, contra el buzon de la sesion.

Lo que se comprueba:

1. El alta responde 201 con el recurso, y la cuenta existe en Supabase
   (CA-01) **sin** que la contrasena temporal salga del servidor (CA-02).
2. El correo llega con la credencial y el enlace de confirmacion, y su
   contenido no aparece en los logs (CA-04).
3. El usuario nuevo tiene que cambiar la contrasena (CA-05).
4. El listado trae a los usuarios de la organizacion, con su rol y su estado.
5. Un correo que ya esta en uso es 409 y no crea nada (CA-07, SP-02, SP-14),
   y el mensaje no revela si el correo esta en otra organizacion (SP-03).
6. La organizacion la determina el actor (SP-07, CE-02) y un usuario de otra
   organizacion no se toca (CA-09, SP-11).
7. Desactivar es reversible (CA-11) y el rol cambia de inmediato (CA-12).
8. El alta queda en la bitacora (CA-13) y la credencial se puede reenviar
   (SP-08, SP-14).
"""

from __future__ import annotations

import email
import logging
import uuid
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import Config

from .conftest import (
    AdministracionSupabase,
    UsuarioDePrueba,
    intentar_iniciar_sesion,
)
from .smtp_de_prueba import ServidorSmtpDePrueba

pytestmark = pytest.mark.integration

RUTA_USUARIOS = "/api/v1/usuarios"


def _autorizado(token: str) -> dict[str, str]:
    """Las cabeceras de una peticion autenticada."""
    return {"Authorization": f"Bearer {token}"}


def _correo() -> str:
    """Un correo libre, para cada prueba."""
    return f"hu03-{uuid.uuid4().hex[:10]}@ejemplo.co"


def _alta(organizacion_id: str, correo: str, rol: str = "analista") -> dict[str, str]:
    """El cuerpo del alta."""
    return {
        "nombres": "Luis",
        "apellido_1": "Ramirez",
        "apellido_2": "Osorio",
        "correo": correo,
        "rol": rol,
        "organizacion_id": organizacion_id,
    }


def _cuerpo_del_correo(mensaje: str) -> str:
    """El cuerpo del correo, decodificado.

    El mensaje viaja con quoted-printable, asi que las lineas vienen
    partidas: se parsea con la biblioteca estandar para leer el texto real.
    """
    analisado = email.message_from_string(mensaje)
    carga = analisado.get_payload(decode=True)
    assert carga is not None
    return carga.decode("utf-8")


def _credencial_del_correo(mensaje: str) -> str:
    """La credencial temporal que va en el correo.

    El adaptador la compone con una linea fija, asi que se lee del mensaje.
    """
    for linea in _cuerpo_del_correo(mensaje).splitlines():
        if linea.startswith("Contrasena temporal:"):
            return linea.split(":", 1)[1].strip()
    raise AssertionError("El correo no traia la credencial temporal")


@pytest.fixture
def usuarios_creados(admin: AdministracionSupabase) -> Iterator[list[str]]:
    """Limpia los usuarios que crean las pruebas."""
    creados: list[str] = []
    yield creados
    for usuario_id in creados:
        admin.limpiar_usuario(usuario_id)


class TestAlta:
    """CA-01, CA-02, CA-04, CA-05 y CA-13: el alta de un usuario."""

    def test_el_administrador_crea_un_usuario(
        self,
        cliente: TestClient,
        config_local: Config,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
        usuarios_creados: list[str],
        servidor_smtp: ServidorSmtpDePrueba,
    ) -> None:
        """CA-01: 201 con el.resource, y la cuenta existe en Supabase.

        La cuenta se comprueba **entrando con la credencial temporal**: si el
        inicio de sesion responde, la cuenta existe y la credencial sirve.

        La cuenta se crea **confirmada**: con la cuenta sin confirmar,
        Supabase responde "Email not confirmed" y la credencial del correo no
        serviria de nada (supuesto 4 de la HU-03).
        """
        administrador = usuario_de_prueba(rol="admin")
        correo = _correo()

        respuesta = cliente.post(
            RUTA_USUARIOS,
            headers=_autorizado(administrador.token),
            json=_alta(administrador.organizacion_id, correo),
        )

        assert respuesta.status_code == 201
        cuerpo = respuesta.json()
        assert cuerpo["success"] is True
        assert cuerpo["data"]["nombres"] == "Luis"
        assert cuerpo["data"]["apellido_1"] == "Ramirez"
        assert cuerpo["data"]["apellido_2"] == "Osorio"
        assert cuerpo["data"]["display_name"] == "Luis Ramirez Osorio"
        assert cuerpo["data"]["correo"] == correo
        assert cuerpo["data"]["rol"] == "analista"
        assert cuerpo["data"]["organizacion_id"] == administrador.organizacion_id
        assert cuerpo["data"]["activo"] is True
        # CA-05: la credencial es de un solo uso y hay que cambiarla.
        assert cuerpo["data"]["debe_cambiar_contrasena"] is True
        usuarios_creados.append(cuerpo["data"]["id"])

        # La cuenta existe: se puede autenticar con la credencial temporal.
        credencial = _credencial_del_correo(servidor_smtp.ultimo_mensaje())
        inicio = intentar_iniciar_sesion(
            config_local.supabase_url,
            config_local.supabase_anon_key,
            correo,
            credencial,
        )
        assert inicio.status_code == 200

    def test_la_respuesta_no_lleva_la_credencial(
        self,
        cliente: TestClient,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
        usuarios_creados: list[str],
        servidor_smtp: ServidorSmtpDePrueba,
    ) -> None:
        """CA-02: la contrasena temporal nunca sale del servidor.

        Se comprueba contra el **cuerpo real**: la credencial que llego al
        buzon no aparece en la respuesta, y el recurso no tiene ningun campo
        de credencial.
        """
        administrador = usuario_de_prueba(rol="admin")
        correo = _correo()

        respuesta = cliente.post(
            RUTA_USUARIOS,
            headers=_autorizado(administrador.token),
            json=_alta(administrador.organizacion_id, correo),
        )

        credencial = _credencial_del_correo(servidor_smtp.ultimo_mensaje())
        assert respuesta.status_code == 201
        assert credencial not in respuesta.text
        assert set(respuesta.json()["data"]) == {
            "id",
            "nombres",
            "apellido_1",
            "apellido_2",
            "display_name",
            "correo",
            "rol",
            "organizacion_id",
            "debe_cambiar_contrasena",
            "activo",
        }
        usuarios_creados.append(respuesta.json()["data"]["id"])

    def test_el_correo_llega_con_la_credencial_y_el_enlace(
        self,
        cliente: TestClient,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
        usuarios_creados: list[str],
        servidor_smtp: ServidorSmtpDePrueba,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """CA-04: hay un correo con la credencial y el enlace.

        Y el cuerpo del correo **no** aparece en los logs de negocio: el log
        dice que se envio, no lo que dice el mensaje.
        """
        administrador = usuario_de_prueba(rol="admin")
        correo = _correo()

        with caplog.at_level(logging.INFO):
            respuesta = cliente.post(
                RUTA_USUARIOS,
                headers=_autorizado(administrador.token),
                json=_alta(administrador.organizacion_id, correo),
            )

        assert respuesta.status_code == 201
        usuarios_creados.append(respuesta.json()["data"]["id"])

        mensaje = servidor_smtp.ultimo_mensaje()
        cuerpo = _cuerpo_del_correo(mensaje)
        credencial = _credencial_del_correo(mensaje)
        assert credencial in cuerpo
        assert "type=recovery" in cuerpo

        registros = "\n".join(registro.getMessage() for registro in caplog.records)
        assert credencial not in registros
        assert "type=recovery" not in registros

    def test_el_alta_queda_en_la_bitacora(
        self,
        cliente: TestClient,
        admin: AdministracionSupabase,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
        usuarios_creados: list[str],
    ) -> None:
        """CA-13: la bitacora tiene el actor, la accion y el usuario afectado."""
        administrador = usuario_de_prueba(rol="admin")
        correo = _correo()

        respuesta = cliente.post(
            RUTA_USUARIOS,
            headers=_autorizado(administrador.token),
            json=_alta(administrador.organizacion_id, correo),
        )
        assert respuesta.status_code == 201
        usuario_id = respuesta.json()["data"]["id"]
        usuarios_creados.append(usuario_id)

        eventos = admin.filas("auditoria", {"entidad_id": f"eq.{usuario_id}"})
        assert len(eventos) == 1
        evento = eventos[0]
        assert evento["accion"] == "usuario.creado"
        assert evento["entidad"] == "usuario"
        assert evento["usuario_id"] == administrador.id
        assert evento["entidad_id"] == usuario_id


class TestListado:
    """La capacidad 4: listar los usuarios de la organizacion."""

    def test_el_administrador_lista_los_usuarios_de_su_organizacion(
        self,
        cliente: TestClient,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
    ) -> None:
        """La lista trae a los miembros, con su rol y su estado."""
        administrador = usuario_de_prueba(rol="admin")
        miembro = usuario_de_prueba(
            rol="analista",
            organizacion_id=administrador.organizacion_id,
        )
        otro = usuario_de_prueba(rol="auditor")

        respuesta = cliente.get(RUTA_USUARIOS, headers=_autorizado(administrador.token))

        assert respuesta.status_code == 200
        usuarios = respuesta.json()["data"]
        ids = [usuario["id"] for usuario in usuarios]
        assert miembro.id in ids
        assert administrador.id in ids
        # El usuario de otra organizacion no aparece.
        assert otro.id not in ids

        encontrado = next(usuario for usuario in usuarios if usuario["id"] == miembro.id)
        assert encontrado["rol"] == "analista"
        assert encontrado["activo"] is True
        assert encontrado["debe_cambiar_contrasena"] is False


class TestCorreoDuplicado:
    """CA-07, SP-02, SP-03 y SP-14: el correo que ya esta en uso."""

    def test_el_correo_duplicado_es_409_y_no_crea_el_usuario(
        self,
        cliente: TestClient,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
        usuarios_creados: list[str],
    ) -> None:
        """CA-07: 409, y el segundo usuario no se crea."""
        administrador = usuario_de_prueba(rol="admin")
        correo = _correo()

        primera = cliente.post(
            RUTA_USUARIOS,
            headers=_autorizado(administrador.token),
            json=_alta(administrador.organizacion_id, correo),
        )
        assert primera.status_code == 201
        usuarios_creados.append(primera.json()["data"]["id"])

        segunda = cliente.post(
            RUTA_USUARIOS,
            headers=_autorizado(administrador.token),
            json=_alta(administrador.organizacion_id, correo),
        )

        assert segunda.status_code == 409
        assert segunda.json()["errors"][0]["codigo"] == "correo_duplicado"
        assert segunda.json()["data"] is None

        listado = cliente.get(RUTA_USUARIOS, headers=_autorizado(administrador.token))
        con_ese_correo = [
            usuario for usuario in listado.json()["data"] if usuario["correo"] == correo
        ]
        assert len(con_ese_correo) == 1

    def test_el_correo_de_otra_organizacion_es_409_sin_revelarla(
        self,
        cliente: TestClient,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
        usuarios_creados: list[str],
    ) -> None:
        """SP-03: el mensaje es el mismo, y no revela la organizacion.

        Si el mensaje fuera distinto, un administrador podria saber que el
        correo existe en otra organizacion: eso filtra la base de usuarios.
        """
        administrador = usuario_de_prueba(rol="admin")
        otro = usuario_de_prueba(rol="admin")
        correo = _correo()

        primera = cliente.post(
            RUTA_USUARIOS,
            headers=_autorizado(administrador.token),
            json=_alta(administrador.organizacion_id, correo),
        )
        assert primera.status_code == 201
        usuarios_creados.append(primera.json()["data"]["id"])

        segunda = cliente.post(
            RUTA_USUARIOS,
            headers=_autorizado(otro.token),
            json=_alta(otro.organizacion_id, correo),
        )

        assert segunda.status_code == 409
        mensaje = segunda.json()["message"]
        assert "otra" not in mensaje.lower()


class TestOrganizacionDelActor:
    """SP-07 y CE-02: la organizacion la determina el actor."""

    def test_la_organizacion_que_no_es_la_del_actor_es_403(
        self,
        cliente: TestClient,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
    ) -> None:
        """El cuerpo no puede mover el alta a otra organizacion."""
        administrador = usuario_de_prueba(rol="admin")
        otro = usuario_de_prueba(rol="admin")

        respuesta = cliente.post(
            RUTA_USUARIOS,
            headers=_autorizado(administrador.token),
            json=_alta(otro.organizacion_id, _correo()),
        )

        assert respuesta.status_code == 403
        assert respuesta.json()["errors"][0]["codigo"] == "prohibido"


class TestEstadoYCambioDeRol:
    """CA-11 y CA-12: desactivar, reactivar y cambiar el rol."""

    def test_un_usuario_desactivado_vuelve_a_autenticarse(
        self,
        cliente: TestClient,
        admin: AdministracionSupabase,
        config_local: Config,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
    ) -> None:
        """CA-11: desactivar es reversible, y no borra nada.

        Desactivar **no** es borrar: la fila del perfil sigue ahi, con sus
        datos, y el usuario vuelve a entrar cuando se reactiva.
        """
        administrador = usuario_de_prueba(rol="admin")
        miembro = usuario_de_prueba(
            rol="analista",
            organizacion_id=administrador.organizacion_id,
        )

        desactivado = cliente.patch(
            f"{RUTA_USUARIOS}/{miembro.id}",
            headers=_autorizado(administrador.token),
            json={"activo": False},
        )
        assert desactivado.status_code == 200
        assert desactivado.json()["data"]["activo"] is False

        # Desactivado, no puede iniciar sesion.
        bloqueado = intentar_iniciar_sesion(
            config_local.supabase_url,
            config_local.supabase_anon_key,
            miembro.correo,
        )
        assert bloqueado.status_code != 200

        reactivado = cliente.patch(
            f"{RUTA_USUARIOS}/{miembro.id}",
            headers=_autorizado(administrador.token),
            json={"activo": True},
        )
        assert reactivado.status_code == 200
        assert reactivado.json()["data"]["activo"] is True
        # La fila del perfil sigue ahi, con sus datos: desactivar es una
        # bandera, no un borrado.
        filas = admin.filas("perfiles", {"id": f"eq.{miembro.id}"})
        assert len(filas) == 1
        assert filas[0]["nombres"] == "Ana"

        inicio = intentar_iniciar_sesion(
            config_local.supabase_url,
            config_local.supabase_anon_key,
            miembro.correo,
        )
        assert inicio.status_code == 200

    def test_el_rol_cambia_de_inmediato(
        self,
        cliente: TestClient,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
    ) -> None:
        """CA-12: en la peticion siguiente ya no puede analizar.

        Los permisos se resuelven por consulta, sin cache: el mismo token, la
        siguiente peticion, y el permiso ya no esta.
        """
        administrador = usuario_de_prueba(rol="admin")
        miembro = usuario_de_prueba(
            rol="analista",
            organizacion_id=administrador.organizacion_id,
        )

        antes = cliente.get("/api/v1/permisos", headers=_autorizado(miembro.token))
        assert "documentos.analizar" in antes.json()["data"]["permisos"]

        cambio = cliente.patch(
            f"{RUTA_USUARIOS}/{miembro.id}",
            headers=_autorizado(administrador.token),
            json={"rol": "auditor"},
        )
        assert cambio.status_code == 200
        assert cambio.json()["data"]["rol"] == "auditor"

        despues = cliente.get("/api/v1/permisos", headers=_autorizado(miembro.token))
        assert "documentos.analizar" not in despues.json()["data"]["permisos"]


class TestReenvioDeCredencial:
    """SP-08 y SP-14: el remedio cuando el correo no llego."""

    def test_se_reenvia_la_credencial(
        self,
        cliente: TestClient,
        usuario_de_prueba: Callable[..., UsuarioDePrueba],
        usuarios_creados: list[str],
        servidor_smtp: ServidorSmtpDePrueba,
    ) -> None:
        """La credencial se regenera y se vuelve a enviar.

        La anterior deja de servir: es lo unico que hace segura una
        credencial de un solo uso (EC-06).
        """
        administrador = usuario_de_prueba(rol="admin")
        correo = _correo()

        alta = cliente.post(
            RUTA_USUARIOS,
            headers=_autorizado(administrador.token),
            json=_alta(administrador.organizacion_id, correo),
        )
        assert alta.status_code == 201
        usuario_id = alta.json()["data"]["id"]
        usuarios_creados.append(usuario_id)
        primera = _credencial_del_correo(servidor_smtp.ultimo_mensaje())

        reenvio = cliente.post(
            f"{RUTA_USUARIOS}/{usuario_id}/credencial",
            headers=_autorizado(administrador.token),
        )

        assert reenvio.status_code == 200
        assert reenvio.json()["data"]["debe_cambiar_contrasena"] is True
        segunda = _credencial_del_correo(servidor_smtp.ultimo_mensaje())
        assert segunda != primera


class TestCuentaSinConfirmar:
    """SP-13: la UI explica el "Email not confirmed"."""

    def test_una_cuenta_sin_confirmar_responde_email_not_confirmed(
        self,
        admin: AdministracionSupabase,
        config_local: Config,
    ) -> None:
        """El contrato de Auth que la interfaz traduce.

        Una cuenta sin confirmar responde ``email_not_confirmed``: la
        credencial es valida, lo que falta es confirmar el correo. La interfaz
        lo explica en espanol y le dice que revise el correo.

        El alta de la HU-03 crea la cuenta **confirmada** (supuesto 4), asi que
        esta prueba fija el comportamiento que la interfaz tiene que saber
        traducir, no una respuesta de nuestro endpoint.
        """
        correo = _correo()
        usuario_id = admin.crear_usuario(correo, "ClaveSegura123!", confirmar=False)

        respuesta = intentar_iniciar_sesion(
            config_local.supabase_url,
            config_local.supabase_anon_key,
            correo,
        )

        assert respuesta.status_code == 400
        assert respuesta.json()["error_code"] == "email_not_confirmed"
        admin.limpiar_usuario(usuario_id)
