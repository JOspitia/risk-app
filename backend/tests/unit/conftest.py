"""Shared fixtures for unit tests.

No unit test opens a socket. The HTTP client is intercepted with
`httpx.MockTransport`, and tokens are signed with the real library: tests
exercise the code, not the network.

The database is also fake, but this is **not a repository mock**: it is an HTTP
transport mock. The repository, row mapping, and queries run for real against
the rows returned by the fake database. A repository mock would not detect a
malformed `select`, which is exactly the kind of failure that layer 5 of
`SKILL.md` 13 is meant to catch.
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
from app.main import create_app

SECRETO_DE_PRUEBA = "secreto-de-prueba-para-firmar-los-tokens-de-las-pruebas"
URL_DE_PRUEBA = "https://ejemplo.supabase.co"
EMISOR_DE_PRUEBA = f"{URL_DE_PRUEBA}/auth/v1"
AUDIENCIA = "authenticated"

USUARIO_ID = "3ad2a179-04be-4023-86ff-9bfb0660adf7"
ORGANIZACION_ID = "c41a0000-0000-4000-8000-000000000001"
SESSION_ID = "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd"

PERFIL_DE_PRUEBA: dict[str, Any] = {
    "id": USUARIO_ID,
    "first_name": "Ana",
    "last_name": "Restrepo",
    "second_last_name": "Duque",
    "display_name": "Ana Restrepo Duque",
    "email": "ana@ejemplo.co",
    "role": "analista",
    "organization_id": ORGANIZACION_ID,
    "must_change_password": False,
    "active": True,
}

MEMBRESIA_DE_PRUEBA: dict[str, Any] = {
    "organization_id": ORGANIZACION_ID,
    "user_id": USUARIO_ID,
    "role": "analista",
}

# Permissions resolved by the database for the test user. This is the
# `analista` role matrix (migration 003); `public.get_effective_permissions()`
# resolves them, not application code.
PERMISOS_DE_PRUEBA: list[str] = [
    "documents.view",
    "documents.analyze",
    "documents.delete",
    "documents.share",
    "files.download",
    "files.delete",
    "templates.view",
    "model_configuration.view",
    "model_configuration.edit",
    "risks.manage",
]


@dataclass
class BaseDeDatosFalsa:
    """Rows returned by the database and requests sent to it."""

    profile: dict[str, Any] | None = field(default_factory=lambda: dict(PERFIL_DE_PRUEBA))
    membership: dict[str, Any] | None = field(default_factory=lambda: dict(MEMBRESIA_DE_PRUEBA))
    # Effective permissions resolved by the database for the test user.
    permissions: list[str] = field(default_factory=lambda: list(PERMISOS_DE_PRUEBA))
    sesiones_revocadas: list[dict[str, Any]] = field(default_factory=list)
    revocaciones: list[dict[str, Any]] = field(default_factory=list)
    audit: list[dict[str, Any]] = field(default_factory=list)
    peticiones: list[httpx.Request] = field(default_factory=list)
    # The `public.health` view. `None` simulates that the migration has not yet
    # been applied: PostgREST returns 404, as it does in reality.
    health_rows: list[dict[str, Any]] | None = field(
        default_factory=lambda: [{"roles_loaded": 3, "permissions_loaded": 14}]
    )
    # Updates requested for `perfiles`.
    cambios_de_perfil: list[dict[str, Any]] = field(default_factory=list)
    # `configuracion_motor` rows: one per scope, as in the database.
    configuraciones: list[dict[str, Any]] = field(default_factory=list)
    # Configuration saves and personal-configuration deletions.
    guardados_de_configuracion: list[dict[str, Any]] = field(default_factory=list)
    eliminaciones_de_configuracion: list[dict[str, Any]] = field(default_factory=list)
    # When True, the database does not respond: simulate Supabase being unavailable.
    caida: bool = False

    def manejar(self, request: httpx.Request) -> httpx.Response:
        self.peticiones.append(request)
        path = request.url.path

        if self.caida:
            raise httpx.ConnectError("la base de datos no responde", request=request)

        if path.endswith("/profiles"):
            if request.method == "PATCH":
                self.cambios_de_perfil.append(
                    {"filtros": dict(request.url.params), "cuerpo": _cuerpo(request)}
                )
                return httpx.Response(204)
            return _json([self.profile] if self.profile else [])
        if path.endswith("/organization_members"):
            return _json([self.membership] if self.membership else [])
        if path.endswith("/revoked_sessions"):
            return _json(self.sesiones_revocadas)
        if path.endswith("/health"):
            if self.health_rows is None:
                return httpx.Response(
                    404,
                    json={
                        "code": "PGRST205",
                        "message": "Could not find the table 'public.health'",
                    },
                )
            return _json(self.health_rows)
        if path.endswith("/rpc/revoke_session"):
            self.revocaciones.append(_cuerpo(request))
            return httpx.Response(204)
        if path.endswith("/rpc/my_permissions"):
            return _json(self.permissions)
        if path.endswith("/rpc/save_model_configuration"):
            cuerpo = _cuerpo(request)
            self.guardados_de_configuracion.append(cuerpo)
            self._guardar_configuracion(cuerpo)
            return httpx.Response(204)
        if path.endswith("/rpc/delete_model_configuration"):
            self.eliminaciones_de_configuracion.append(_cuerpo(request))
            self.configuraciones = [
                row
                for row in self.configuraciones
                if not (row["scope"] == "user" and row.get("user_id") == USUARIO_ID)
            ]
            return httpx.Response(204)
        if path.endswith("/model_configurations"):
            return _json(_filtrar(self.configuraciones, dict(request.url.params)))
        if path.endswith("/audit_log"):
            self.audit.append(_cuerpo(request))
            return httpx.Response(201)
        return httpx.Response(404, json={"code": "PGRST205", "message": "ruta desconocida"})

    def _guardar_configuracion(self, cuerpo: dict[str, Any]) -> None:
        """Emulate the database `upsert`: one row per scope.

        An existing row in that scope is **updated**: no one can have two
        personal configurations (HU-04, section 6).
        """
        ambito = str(cuerpo["p_scope"])
        columna = "user_id" if ambito == "user" else "organization_id"
        parametro = "p_user_id" if ambito == "user" else "p_organization_id"
        valor = cuerpo.get(parametro)
        row = {
            "user_id": cuerpo.get("p_user_id"),
            "organization_id": cuerpo.get("p_organization_id"),
            "scope": ambito,
            "model": cuerpo["p_model"],
            "execution_mode": cuerpo["p_execution_mode"],
            "chunk_size_pages": cuerpo["p_chunk_size_pages"],
            "overlap_pages": cuerpo["p_overlap_pages"],
            "context_window": cuerpo["p_context_window"],
            "temperature": cuerpo["p_temperature"],
        }
        for indice, existente in enumerate(self.configuraciones):
            if existente["scope"] == ambito and existente.get(columna) == valor:
                self.configuraciones[indice] = row
                return
        self.configuraciones.append(row)


def _filtrar(rows: list[dict[str, Any]], params: dict[str, str]) -> list[dict[str, Any]]:
    """Apply the PostgREST filters used by the repository: `eq.` and `is.null`."""
    result = rows
    for name, valor in params.items():
        if name in {"select", "limit", "order"}:
            continue
        if valor.startswith("eq."):
            esperado = valor[len("eq.") :]
            result = [row for row in result if str(row.get(name)) == esperado]
        elif valor == "is.null":
            result = [row for row in result if row.get(name) is None]
    return result


def _json(cuerpo: Any) -> httpx.Response:
    return httpx.Response(200, json=cuerpo)


def _cuerpo(request: httpx.Request) -> dict[str, Any]:
    return json.loads(request.content.decode("utf-8") or "{}")


@pytest.fixture
def config_de_prueba() -> Config:
    """Build the process configuration directly.

    `tests/conftest.py` clears environment variables, so each test builds its
    `Config` directly, as `test_salud.py` does.
    """
    return Config(
        supabase_url=URL_DE_PRUEBA,
        supabase_anon_key="pub",
        supabase_service_role_key="srv",
        supabase_jwt_secret=SECRETO_DE_PRUEBA,
    )


@pytest.fixture
def secreto_de_prueba() -> str:
    """Return the secret used to sign test tokens.

    PyJWT warns when an HMAC key is shorter than 32 bytes, and `pyproject.toml`
    treats warnings as errors, so the test key is intentionally long.
    """
    return SECRETO_DE_PRUEBA


@pytest.fixture
def token_de_prueba() -> Callable[..., str]:
    """Sign a token with the test secret; claims can be overridden."""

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
    """The real application with its HTTP transport intercepted."""
    http = httpx.AsyncClient(
        base_url=f"{URL_DE_PRUEBA}/rest/v1/",
        headers={"apikey": config_de_prueba.supabase_anon_key},
        transport=httpx.MockTransport(base_de_datos.manejar),
    )
    with TestClient(create_app(config=config_de_prueba, cliente_http=http)) as cliente_http:
        yield cliente_http
