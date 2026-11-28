"""Piezas compartidas por las pruebas unitarias.

Ninguna prueba unitaria abre un socket. El cliente HTTP se intercepta con
`httpx.MockTransport` y el token se firma con la libreria real: lo que se
prueba es el codigo, no la red.

La base de datos tambien es falsa, pero **no es un mock del repositorio**: es
un mock del transporte HTTP. El repositorio, el mapeo de filas y las consultas
se ejecutan de verdad contra las filas que la base falsa devuelve. Un mock del
repositorio no detectaria un `select` mal escrito, y esa es exactamente la
clase de fallo que la capa 5 de `SKILL.md` 13 busca.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.main import crear_app

SECRETO_DE_PRUEBA = "secreto-de-prueba-para-firmar-los-tokens-de-las-pruebas"
URL_DE_PRUEBA = "https://ejemplo.supabase.co"
EMISOR_DE_PRUEBA = f"{URL_DE_PRUEBA}/auth/v1"
AUDIENCIA = "authenticated"

USUARIO_ID = "3ad2a179-04be-4023-86ff-9bfb0660adf7"
ORGANIZACION_ID = "c41a0000-0000-4000-8000-000000000001"
SESSION_ID = "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd"

PERFIL_DE_PRUEBA: dict[str, Any] = {
    "id": USUARIO_ID,
    "nombres": "Ana",
    "apellido_1": "Restrepo",
    "apellido_2": "Duque",
    "display_name": "Ana Restrepo Duque",
    "correo": "ana@ejemplo.co",
    "rol": "analista",
    "organizacion_id": ORGANIZACION_ID,
    "debe_cambiar_contrasena": False,
    "activo": True,
}

MEMBRESIA_DE_PRUEBA: dict[str, Any] = {
    "organizacion_id": ORGANIZACION_ID,
    "usuario_id": USUARIO_ID,
    "rol": "analista",
}

# Los permisos que la base resuelve para el usuario de prueba. Es la matriz
# del rol `analista` (migracion 003): la base los resuelve con
# `public.mis_permisos()`, no el codigo.
PERMISOS_DE_PRUEBA: list[str] = [
    "documentos.ver",
    "documentos.analizar",
    "documentos.borrar",
    "documentos.compartir",
    "archivos.descargar",
    "archivos.eliminar",
    "plantillas.ver",
    "configuracion.ver",
    "configuracion.editar",
]


@dataclass
class BaseDeDatosFalsa:
    """Las filas que la base de datos devuelve, y lo que se le pidio."""

    perfil: dict[str, Any] | None = field(default_factory=lambda: dict(PERFIL_DE_PRUEBA))
    membresia: dict[str, Any] | None = field(default_factory=lambda: dict(MEMBRESIA_DE_PRUEBA))
    # Los permisos efectivos que resuelve la base para el usuario de prueba.
    permisos: list[str] = field(default_factory=lambda: list(PERMISOS_DE_PRUEBA))
    sesiones_revocadas: list[dict[str, Any]] = field(default_factory=list)
    revocaciones: list[dict[str, Any]] = field(default_factory=list)
    auditoria: list[dict[str, Any]] = field(default_factory=list)
    peticiones: list[httpx.Request] = field(default_factory=list)
    # La vista `public.salud`. `None` simula que la migracion todavia no esta
    # aplicada: PostgREST responde 404, que es lo que responde de verdad.
    salud: list[dict[str, Any]] | None = field(
        default_factory=lambda: [{"roles_cargados": 3, "permisos_cargados": 14}]
    )
    # Los cambios que se le pidieron a `perfiles`.
    cambios_de_perfil: list[dict[str, Any]] = field(default_factory=list)
    # Las filas de `configuracion_motor`: una por ambito, como en la base.
    configuraciones: list[dict[str, Any]] = field(default_factory=list)
    # Los guardados de la configuracion, y los borrados de la personal.
    guardados_de_configuracion: list[dict[str, Any]] = field(default_factory=list)
    eliminaciones_de_configuracion: list[dict[str, Any]] = field(default_factory=list)
    # Cuando es True, la base no responde: se simula que Supabase no esta.
    caida: bool = False

    def manejar(self, request: httpx.Request) -> httpx.Response:
        self.peticiones.append(request)
        ruta = request.url.path

        if self.caida:
            raise httpx.ConnectError("la base de datos no responde", request=request)

        if ruta.endswith("/perfiles"):
            if request.method == "PATCH":
                self.cambios_de_perfil.append(
                    {"filtros": dict(request.url.params), "cuerpo": _cuerpo(request)}
                )
                return httpx.Response(204)
            return _json([self.perfil] if self.perfil else [])
        if ruta.endswith("/organizaciones_miembros"):
            return _json([self.membresia] if self.membresia else [])
        if ruta.endswith("/sesiones_revocadas"):
            return _json(self.sesiones_revocadas)
        if ruta.endswith("/salud"):
            if self.salud is None:
                return httpx.Response(
                    404,
                    json={
                        "code": "PGRST205",
                        "message": "Could not find the table 'public.salud'",
                    },
                )
            return _json(self.salud)
        if ruta.endswith("/rpc/revocar_sesion"):
            self.revocaciones.append(_cuerpo(request))
            return httpx.Response(204)
        if ruta.endswith("/rpc/mis_permisos"):
            return _json(self.permisos)
        if ruta.endswith("/rpc/guardar_configuracion_motor"):
            cuerpo = _cuerpo(request)
            self.guardados_de_configuracion.append(cuerpo)
            self._guardar_configuracion(cuerpo)
            return httpx.Response(204)
        if ruta.endswith("/rpc/eliminar_configuracion_motor"):
            self.eliminaciones_de_configuracion.append(_cuerpo(request))
            self.configuraciones = [
                fila
                for fila in self.configuraciones
                if not (
                    fila["ambito"] == "usuario"
                    and fila.get("usuario_id") == USUARIO_ID
                )
            ]
            return httpx.Response(204)
        if ruta.endswith("/configuracion_motor"):
            return _json(_filtrar(self.configuraciones, dict(request.url.params)))
        if ruta.endswith("/auditoria"):
            self.auditoria.append(_cuerpo(request))
            return httpx.Response(201)
        return httpx.Response(404, json={"code": "PGRST205", "message": "ruta desconocida"})

    def _guardar_configuracion(self, cuerpo: dict[str, Any]) -> None:
        """El `upsert` de la base: una fila por ambito.

        La fila que ya existe de ese ambito **se actualiza**: nadie puede
        tener dos configuraciones personales (HU-04, seccion 6).
        """
        ambito = str(cuerpo["p_ambito"])
        columna = "usuario_id" if ambito == "usuario" else "organizacion_id"
        valor = cuerpo.get(columna)
        fila = {
            "usuario_id": cuerpo.get("p_usuario_id"),
            "organizacion_id": cuerpo.get("p_organizacion_id"),
            "ambito": ambito,
            "modelo": cuerpo["p_modelo"],
            "modo_ejecucion": cuerpo["p_modo_ejecucion"],
            "tamano_chunk_paginas": cuerpo["p_tamano_chunk_paginas"],
            "overlap_paginas": cuerpo["p_overlap_paginas"],
            "ventana_contexto": cuerpo["p_ventana_contexto"],
            "temperatura": cuerpo["p_temperatura"],
        }
        for indice, existente in enumerate(self.configuraciones):
            if existente["ambito"] == ambito and existente.get(columna) == valor:
                self.configuraciones[indice] = fila
                return
        self.configuraciones.append(fila)


def _filtrar(filas: list[dict[str, Any]], params: dict[str, str]) -> list[dict[str, Any]]:
    """Los filtros de PostgREST que usa el repositorio: `eq.` y `is.null`."""
    resultado = filas
    for nombre, valor in params.items():
        if nombre in {"select", "limit", "order"}:
            continue
        if valor.startswith("eq."):
            esperado = valor[len("eq.") :]
            resultado = [fila for fila in resultado if str(fila.get(nombre)) == esperado]
        elif valor == "is.null":
            resultado = [fila for fila in resultado if fila.get(nombre) is None]
    return resultado


def _json(cuerpo: Any) -> httpx.Response:
    return httpx.Response(200, json=cuerpo)


def _cuerpo(request: httpx.Request) -> dict[str, Any]:
    return json.loads(request.content.decode("utf-8") or "{}")


@pytest.fixture
def config_de_prueba() -> Config:
    """La configuracion del proceso, construida a mano.

    `tests/conftest.py` borra las variables del entorno: cada prueba construye
    su `Config` a mano, como hace `test_salud.py`.
    """
    return Config(
        supabase_url=URL_DE_PRUEBA,
        supabase_anon_key="pub",
        supabase_service_role_key="srv",
        supabase_jwt_secret=SECRETO_DE_PRUEBA,
    )


@pytest.fixture
def secreto_de_prueba() -> str:
    """El secreto con el que se firman los tokens de prueba.

    PyJWT avisa cuando la clave HMAC es mas corta de 32 bytes, y el
    `pyproject.toml` convierte los avisos en errores: la clave de prueba es
    larga a proposito.
    """
    return SECRETO_DE_PRUEBA


@pytest.fixture
def token_de_prueba() -> Callable[..., str]:
    """Firma un token con el secreto de prueba. Los claims se pueden alterar."""

    def _crear(**desviaciones: Any) -> str:
        ahora = int(time.time())
        claims: dict[str, Any] = {
            "iss": EMISOR_DE_PRUEBA,
            "sub": USUARIO_ID,
            "aud": AUDIENCIA,
            "exp": ahora + 3600,
            "iat": ahora,
            "session_id": SESSION_ID,
            "email": "ana@ejemplo.co",
            "role": "authenticated",
        }
        claims.update(desviaciones)
        return jwt.encode(claims, SECRETO_DE_PRUEBA, algorithm="HS256")

    return _crear


@pytest.fixture
def base_de_datos() -> BaseDeDatosFalsa:
    return BaseDeDatosFalsa()


@pytest.fixture
def cliente(base_de_datos: BaseDeDatosFalsa, config_de_prueba: Config) -> Iterator[TestClient]:
    """La aplicacion real, con el transporte HTTP interceptado."""
    http = httpx.AsyncClient(
        base_url=f"{URL_DE_PRUEBA}/rest/v1/",
        headers={"apikey": config_de_prueba.supabase_anon_key},
        transport=httpx.MockTransport(base_de_datos.manejar),
    )
    with TestClient(crear_app(config=config_de_prueba, cliente_http=http)) as cliente_http:
        yield cliente_http
