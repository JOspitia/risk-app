"""Pruebas de los casos de uso de administracion de usuarios.

Lo que se prueba aqui es la **regla** del caso de uso, no el SQL:

1. El permiso se comprueba **en el caso de uso** y **antes** de consultar
   nada: sin `usuarios.gestionar` la respuesta es 403 y no se crea nada
   (CA-06, SP-01).
2. Un rol que no existe en la matriz es 422 y **el usuario no se crea**
   (SP-06).
3. Si el proveedor de correo falla, la cuenta **queda creada** y la respuesta
   lo dice (SP-08, CA-14).
4. Un usuario desactivado no se edita sin reactivarlo (SP-12), un
   administrador no se quita permisos a si mismo (SP-10) y la organizacion no
   se queda sin un administrador activo (SP-09).
5. Un usuario de **otra** organizacion es 403, no 404: la cuenta existe, pero
   no es de este equipo (SP-11, CA-09).

La regla del **nombre completo** y la del **correo canonico** estan en el
dominio, y el SQL de verdad se prueba contra el Supabase local, en
`tests/integration/test_administrar_usuarios.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.application.audit.contexto import AuditContext
from app.application.dto.usuario import (
    CrearUsuarioCommand,
    ModificarUsuarioCommand,
)
from app.application.use_cases.crear_usuario import CrearUsuario
from app.application.use_cases.modificar_usuario import ModificarUsuario
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.entities.perfil import Membresia, Perfil
from app.domain.entities.rol import Rol
from app.domain.errors import (
    CambioDeRolPropioError,
    NotificacionFallidaError,
    ProhibidoError,
    RolDesconocidoError,
    UltimoAdministradorError,
    UsuarioDesactivadoError,
)
from app.domain.services.permisos import Permisos

pytestmark = pytest.mark.unit

USUARIO_ADMIN = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
USUARIO_ANALISTA = UUID("5c1b2a30-11bb-4c44-9a11-0f1e2d3c4b5a")
USUARIO_EXTERNO = UUID("7e2c3b41-22cc-4d55-8b22-1a2b3c4d5e6f")
ORGANIZACION_ID = UUID("c41a0000-0000-4000-8000-000000000001")

PERMISOS_ADMIN = ("usuarios.gestionar", "documentos.ver", "documentos.analizar")
PERMISOS_ANALISTA = ("documentos.ver", "documentos.analizar")

CATALOGO = (
    Rol(
        clave="admin",
        nombre="Administrador",
        descripcion=None,
        is_system=True,
        permisos=PERMISOS_ADMIN,
    ),
    Rol(
        clave="analista",
        nombre="Analista",
        descripcion=None,
        is_system=True,
        permisos=PERMISOS_ANALISTA,
    ),
)


def _perfil(
    usuario_id: UUID = USUARIO_ANALISTA,
    rol: str = "analista",
    activo: bool = True,
) -> Perfil:
    return Perfil(
        id=usuario_id,
        nombres="Ana",
        apellido_1="Restrepo",
        apellido_2=None,
        display_name="Ana Restrepo",
        correo=f"{usuario_id.hex[:6]}@ejemplo.co",
        rol=rol,
        organizacion_id=ORGANIZACION_ID,
        debe_cambiar_contrasena=False,
        activo=activo,
    )


class PerfilesEnMemoria:
    """El puerto de perfiles, en memoria."""

    def __init__(self, perfiles: Sequence[Perfil] = ()) -> None:
        self.perfiles: dict[UUID, Perfil] = {perfil.id: perfil for perfil in perfiles}

    async def obtener(self, usuario_id: UUID) -> Perfil | None:
        return self.perfiles.get(usuario_id)

    async def membresia_actual(self, usuario_id: UUID) -> Membresia | None:
        return None

    async def confirmar_cambio_de_contrasena(self, usuario_id: UUID) -> None:
        return None

    async def listar(self, usuario_ids: Sequence[UUID]) -> Sequence[Perfil]:
        return [
            self.perfiles[usuario_id]
            for usuario_id in usuario_ids
            if usuario_id in self.perfiles
        ]

    async def registrar(self, perfil: Perfil) -> None:
        self.perfiles[perfil.id] = perfil

    async def cambiar_rol(self, usuario_id: UUID, rol: str) -> None:
        self.perfiles[usuario_id] = replace(self.perfiles[usuario_id], rol=rol)

    async def cambiar_estado(self, usuario_id: UUID, activo: bool) -> None:
        self.perfiles[usuario_id] = replace(self.perfiles[usuario_id], activo=activo)

    async def marcar_debe_cambiar_contrasena(self, usuario_id: UUID) -> None:
        return None


class MembresiasEnMemoria:
    """El puerto de membresias, en memoria."""

    def __init__(self, membresias: Sequence[Membresia] = ()) -> None:
        self.membresias: list[Membresia] = list(membresias)

    async def registrar(self, organizacion_id: UUID, usuario_id: UUID, rol: str) -> None:
        self.membresias.append(
            Membresia(organizacion_id=organizacion_id, usuario_id=usuario_id, rol=rol),
        )

    async def cambiar_rol(
        self,
        organizacion_id: UUID,
        usuario_id: UUID,
        rol: str,
    ) -> None:
        for indice, membresia in enumerate(self.membresias):
            if (
                membresia.organizacion_id == organizacion_id
                and membresia.usuario_id == usuario_id
            ):
                self.membresias[indice] = Membresia(
                    organizacion_id=organizacion_id,
                    usuario_id=usuario_id,
                    rol=rol,
                )

    async def buscar(
        self,
        organizacion_id: UUID,
        usuario_id: UUID,
    ) -> Membresia | None:
        for membresia in self.membresias:
            if (
                membresia.organizacion_id == organizacion_id
                and membresia.usuario_id == usuario_id
            ):
                return membresia
        return None

    async def listar(self, organizacion_id: UUID) -> Sequence[Membresia]:
        return [
            membresia
            for membresia in self.membresias
            if membresia.organizacion_id == organizacion_id
        ]


class CatalogoEnMemoria:
    """El puerto del catalogo de roles, en memoria."""

    def __init__(self, roles: Sequence[Rol] = CATALOGO) -> None:
        self.roles: dict[str, Rol] = {rol.clave: rol for rol in roles}

    async def listar(self) -> Sequence[Rol]:
        return list(self.roles.values())

    async def obtener(self, clave: str) -> Rol | None:
        return self.roles.get(clave)


class AdministradorEnMemoria:
    """El puerto de aprovisionamiento, en memoria. Deja rastro de las llamadas."""

    def __init__(self, existentes: Sequence[UUID] = ()) -> None:
        self.llamadas: list[str] = []
        self.creados: list[tuple[str, str]] = []
        self.existentes: set[UUID] = set(existentes)

    async def crear(self, correo: str, contrasena_temporal: str) -> UUID:
        self.llamadas.append("crear")
        self.creados.append((correo, contrasena_temporal))
        return USUARIO_ANALISTA

    async def existe(self, usuario_id: UUID) -> bool:
        self.llamadas.append("existe")
        return usuario_id in self.existentes

    async def enlace_de_confirmacion(self, correo: str) -> str:
        self.llamadas.append("enlace")
        return f"https://ejemplo.co/confirmar?correo={correo}"

    async def establecer_contrasena(self, usuario_id: UUID, contrasena: str) -> None:
        self.llamadas.append("establecer_contrasena")

    async def desactivar(self, usuario_id: UUID) -> None:
        self.llamadas.append("desactivar")

    async def reactivar(self, usuario_id: UUID) -> None:
        self.llamadas.append("reactivar")

    async def eliminar(self, usuario_id: UUID) -> None:
        self.llamadas.append("eliminar")


class NotificadorEnMemoria:
    """El puerto de correo, en memoria. Puede fallar, como el proveedor real."""

    def __init__(self, falla: bool = False) -> None:
        self.falla = falla
        self.enviados: list[tuple[str, str, str]] = []

    async def enviar_credencial_temporal(
        self,
        correo: str,
        contrasena_temporal: str,
        enlace_confirmacion: str,
    ) -> None:
        if self.falla:
            raise RuntimeError("el proveedor de correo no responde")
        self.enviados.append((correo, contrasena_temporal, enlace_confirmacion))


class AuditoriaEnMemoria:
    """El puerto de la bitacora, en memoria."""

    def __init__(self) -> None:
        self.eventos: list[EventoAuditoria] = []

    async def registrar(self, evento: EventoAuditoria) -> None:
        self.eventos.append(evento)


def _contexto(con_permiso: bool = True, usuario_id: UUID = USUARIO_ADMIN) -> AuditContext:
    """El contexto del actor."""
    return AuditContext(
        usuario_id=usuario_id,
        nombre="Ana Prueba",
        organizacion_id=ORGANIZACION_ID,
        permisos=Permisos({"usuarios.gestionar"}) if con_permiso else Permisos(),
    )


def _alta(rol: str = "analista") -> CrearUsuarioCommand:
    return CrearUsuarioCommand(
        nombres="Luis",
        apellido_1="Ramirez",
        apellido_2="Osorio",
        correo="Luis@Ejemplo.co",
        rol=rol,
        organizacion_id=ORGANIZACION_ID,
    )


class TestPermiso:
    """CA-06 y SP-01: sin `usuarios.gestionar` no se crea nada."""

    async def test_sin_el_permiso_no_se_crea_el_usuario(self) -> None:
        administrador = AdministradorEnMemoria()
        caso = CrearUsuario(
            perfiles=PerfilesEnMemoria(),
            membresias=MembresiasEnMemoria(),
            catalogo=CatalogoEnMemoria(),
            administrador=administrador,
            notificador=NotificadorEnMemoria(),
            auditoria=AuditoriaEnMemoria(),
        )

        with pytest.raises(ProhibidoError) as excepcion:
            await caso.ejecutar(_alta(), _contexto(con_permiso=False))

        assert excepcion.value.status_http == 403
        assert excepcion.value.codigo == "prohibido"
        assert administrador.llamadas == []


class TestRolDesconocido:
    """SP-06: un rol que no existe es 422 y el usuario no se crea."""

    async def test_un_rol_desconocido_no_crea_el_usuario(self) -> None:
        administrador = AdministradorEnMemoria()
        caso = CrearUsuario(
            perfiles=PerfilesEnMemoria(),
            membresias=MembresiasEnMemoria(),
            catalogo=CatalogoEnMemoria(),
            administrador=administrador,
            notificador=NotificadorEnMemoria(),
            auditoria=AuditoriaEnMemoria(),
        )

        with pytest.raises(RolDesconocidoError) as excepcion:
            await caso.ejecutar(_alta(rol="superadmin"), _contexto())

        assert excepcion.value.status_http == 422
        assert excepcion.value.codigo == "rol_desconocido"
        assert administrador.llamadas == []


class TestFalloDelCorreo:
    """SP-08 y CA-14: la cuenta queda creada y la respuesta lo dice."""

    async def test_el_fallo_del_correo_deja_la_cuenta_creada(self) -> None:
        administrador = AdministradorEnMemoria()
        auditoria = AuditoriaEnMemoria()
        caso = CrearUsuario(
            perfiles=PerfilesEnMemoria(),
            membresias=MembresiasEnMemoria(),
            catalogo=CatalogoEnMemoria(),
            administrador=administrador,
            notificador=NotificadorEnMemoria(falla=True),
            auditoria=auditoria,
        )

        with pytest.raises(NotificacionFallidaError) as excepcion:
            await caso.ejecutar(_alta(), _contexto())

        assert excepcion.value.status_http == 500
        assert excepcion.value.codigo == "notificacion_fallida"
        # La cuenta se creo y **no se borra**: hay que reenviar la credencial.
        assert len(administrador.creados) == 1
        assert "eliminar" not in administrador.llamadas
        assert "reenv" in excepcion.value.mensaje.lower()
        # Y el alta queda en la bitacora: el hecho ocurrio.
        assert [evento.accion for evento in auditoria.eventos] == ["usuario.creado"]


class TestUltimoAdministrador:
    """SP-09 y CA-10: la organizacion no puede quedar sin administrador."""

    async def test_no_se_desactiva_al_ultimo_administrador(self) -> None:
        perfiles = PerfilesEnMemoria([_perfil(USUARIO_ADMIN, rol="admin")])
        membresias = MembresiasEnMemoria(
            [Membresia(organizacion_id=ORGANIZACION_ID, usuario_id=USUARIO_ADMIN, rol="admin")],
        )
        administrador = AdministradorEnMemoria()
        caso = ModificarUsuario(
            perfiles=perfiles,
            membresias=membresias,
            catalogo=CatalogoEnMemoria(),
            administrador=administrador,
            auditoria=AuditoriaEnMemoria(),
        )

        with pytest.raises(UltimoAdministradorError) as excepcion:
            await caso.ejecutar(
                ModificarUsuarioCommand(usuario_id=USUARIO_ADMIN, activo=False),
                _contexto(),
            )

        assert excepcion.value.status_http == 422
        assert excepcion.value.codigo == "ultimo_administrador"
        assert "desactivar" not in administrador.llamadas


class TestCambioDeRolPropio:
    """SP-10: un administrador no se quita permisos a si mismo."""

    async def test_no_se_cambia_a_si_mismo_un_rol_con_menos_permisos(self) -> None:
        perfiles = PerfilesEnMemoria([_perfil(USUARIO_ADMIN, rol="admin")])
        membresias = MembresiasEnMemoria(
            [Membresia(organizacion_id=ORGANIZACION_ID, usuario_id=USUARIO_ADMIN, rol="admin")],
        )
        caso = ModificarUsuario(
            perfiles=perfiles,
            membresias=membresias,
            catalogo=CatalogoEnMemoria(),
            administrador=AdministradorEnMemoria(),
            auditoria=AuditoriaEnMemoria(),
        )

        with pytest.raises(CambioDeRolPropioError) as excepcion:
            await caso.ejecutar(
                ModificarUsuarioCommand(usuario_id=USUARIO_ADMIN, rol="analista"),
                _contexto(),
            )

        assert excepcion.value.status_http == 422
        assert excepcion.value.codigo == "cambio_de_rol_propio"


class TestUsuarioDesactivado:
    """SP-12: un usuario desactivado no se edita sin reactivarlo."""

    async def test_no_se_cambia_el_rol_de_un_usuario_desactivado(self) -> None:
        perfiles = PerfilesEnMemoria([_perfil(USUARIO_ANALISTA, activo=False)])
        membresias = MembresiasEnMemoria(
            [
                Membresia(
                    organizacion_id=ORGANIZACION_ID,
                    usuario_id=USUARIO_ANALISTA,
                    rol="analista",
                ),
            ],
        )
        caso = ModificarUsuario(
            perfiles=perfiles,
            membresias=membresias,
            catalogo=CatalogoEnMemoria(),
            administrador=AdministradorEnMemoria(),
            auditoria=AuditoriaEnMemoria(),
        )

        with pytest.raises(UsuarioDesactivadoError) as excepcion:
            await caso.ejecutar(
                ModificarUsuarioCommand(usuario_id=USUARIO_ANALISTA, rol="admin"),
                _contexto(),
            )

        assert excepcion.value.status_http == 422
        assert excepcion.value.codigo == "usuario_desactivado"


class TestAislamientoEntreOrganizaciones:
    """SP-11 y CA-09: un usuario de otra organizacion es 403."""

    async def test_un_usuario_de_otra_organizacion_es_403(self) -> None:
        administrador = AdministradorEnMemoria(existentes=[USUARIO_EXTERNO])
        caso = ModificarUsuario(
            perfiles=PerfilesEnMemoria(),
            membresias=MembresiasEnMemoria(),
            catalogo=CatalogoEnMemoria(),
            administrador=administrador,
            auditoria=AuditoriaEnMemoria(),
        )

        with pytest.raises(ProhibidoError) as excepcion:
            await caso.ejecutar(
                ModificarUsuarioCommand(usuario_id=USUARIO_EXTERNO, rol="analista"),
                _contexto(),
            )

        assert excepcion.value.status_http == 403
        assert excepcion.value.codigo == "prohibido"


class TestValidacionDeLaPeticion:
    """SP-04 y SP-05: la peticion se valida antes de tocar nada."""

    def test_falta_un_campo_obligatorio_es_422(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        respuesta = cliente.post(
            "/api/v1/usuarios",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
            json={
                "apellido_1": "Ramirez",
                "correo": "luis@ejemplo.co",
                "rol": "analista",
                "organizacion_id": str(ORGANIZACION_ID),
            },
        )

        assert respuesta.status_code == 422
        assert respuesta.json()["errors"][0]["codigo"] == "validacion_request"

    def test_el_correo_no_tiene_formato_valido_es_422(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        respuesta = cliente.post(
            "/api/v1/usuarios",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
            json={
                "nombres": "Luis",
                "apellido_1": "Ramirez",
                "correo": "esto-no-es-un-correo",
                "rol": "analista",
                "organizacion_id": str(ORGANIZACION_ID),
            },
        )

        assert respuesta.status_code == 422
        assert respuesta.json()["errors"][0]["codigo"] == "validacion_request"


class TestCredencialTemporal:
    """CA-03: la credencial la genera el sistema, con `secrets`."""

    def test_la_contrasena_temporal_es_criptografica(self) -> None:
        from app.domain.services import credenciales

        primera = credenciales.generar_contrasena_temporal()
        segunda = credenciales.generar_contrasena_temporal()

        assert len(primera) == 20
        assert primera != segunda
        # El generador es criptografico: `secrets`, no `random`.
        fuente = Path(credenciales.__file__).read_text(encoding="utf-8")
        assert "secrets.choice" in fuente
        assert "import random" not in fuente


class TestServiceRole:
    """CA-08: la llave de servicio no sale del adaptador de administracion."""

    async def test_el_service_role_solo_habla_con_la_api_de_identidad(self) -> None:
        import httpx

        from app.adapters.supabase.admin import AdministradorUsuariosSupabase
        from app.config import Config

        peticiones: list[httpx.Request] = []

        def manejar(peticion: httpx.Request) -> httpx.Response:
            peticiones.append(peticion)
            return httpx.Response(200, json={"id": str(USUARIO_ANALISTA)})

        config = Config(
            supabase_url="https://ejemplo.supabase.co",
            supabase_anon_key="pub",
            supabase_service_role_key="llave-de-servicio",
        )
        http = httpx.AsyncClient(transport=httpx.MockTransport(manejar))
        adaptador = AdministradorUsuariosSupabase(http, config)

        await adaptador.crear("luis@ejemplo.co", "ClaveTemporal1")

        assert peticiones
        for peticion in peticiones:
            # La llave de servicio no llega a los datos de negocio: el
            # adaptador habla solo con la API de administracion de Auth.
            assert "/rest/v1/" not in str(peticion.url)
            assert peticion.headers["apikey"] == "llave-de-servicio"

    def test_el_service_role_no_se_nombra_en_ningun_otro_modulo(self) -> None:
        import app

        raiz = Path(app.__file__).parent
        con_llave = {
            ruta
            for ruta in raiz.rglob("*.py")
            if "supabase_service_role_key" in ruta.read_text(encoding="utf-8")
        }

        # Tres sitios y ni uno mas: donde se declara la variable, donde se
        # informa si esta configurada (la sonda de salud, que no la envia) y
        # donde se envia (el adaptador de administracion).
        assert con_llave <= {
            raiz / "config.py",
            raiz / "adapters" / "http" / "salud.py",
            raiz / "adapters" / "supabase" / "admin.py",
        }
