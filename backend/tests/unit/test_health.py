"""Tests for the health router.

The health router has **two** probes, each with a different responsibility:

1. `GET /health` is the **liveness probe**: it checks that the process is
   alive. **It does not access the database**, so it always returns 200. The
   container's `HEALTHCHECK` uses it: if it depended on Supabase, a database
   outage would cause a healthy container to restart in a loop.
2. `GET /ready` is the **readiness probe**: it queries the public
    `public.health` view to determine whether the service can receive traffic. It
   returns 503 if Supabase is unavailable or the schema has not been applied.

Both also return the **same envelope** as the rest of the API: one response
shape, even for an endpoint without a token. Neither leaks information: an
unauthenticated route that returns the Supabase URL or JWT issuer is open to
anyone who calls it.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Config

from .conftest import BaseDeDatosFalsa

pytestmark = pytest.mark.unit

CAMPOS_DEL_ENVELOPE = {"success", "message", "data", "errors", "timestamp"}


class TestHealth:
    """Checks whether the process is alive."""

    def test_returns_200(self, cliente: TestClient) -> None:
        response = cliente.get("/health")
        assert response.status_code == 200

    def test_returns_ok_status(self, cliente: TestClient) -> None:
        response = cliente.get("/health")
        assert response.json()["data"] == {"state": "ok"}

    def test_returns_api_envelope(self, cliente: TestClient) -> None:
        """The probe uses the same shape as the rest of the API.

        An endpoint without a token also returns an envelope, so the client does
        not have to learn a second response shape.
        """
        cuerpo = cliente.get("/health").json()
        assert set(cuerpo) == CAMPOS_DEL_ENVELOPE
        assert cuerpo["success"] is True
        assert cuerpo["errors"] is None

    def test_does_not_require_authentication(self, cliente: TestClient) -> None:
        """No token is required, and no authentication challenge is sent.

        This allows it to serve as the `HEALTHCHECK`: if authentication were
        required, the container would be marked down even when the API worked.
        """
        response = cliente.get("/health")
        assert response.status_code == 200
        assert "www-authenticate" not in {clave.lower() for clave in response.headers}

    def test_does_not_query_database(
        self,
        cliente: TestClient,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        """The liveness probe does not depend on Supabase.

        If it depended on the database, a Supabase outage would make the
        orchestrator repeatedly restart a perfectly healthy FastAPI container.
        """
        cliente.get("/health")
        assert base_de_datos.peticiones == []

    def test_returns_200_even_when_database_is_unavailable(
        self,
        cliente: TestClient,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        base_de_datos.caida = True
        response = cliente.get("/health")
        assert response.status_code == 200


class TestReady:
    """Checks readiness: the database responds and the schema is applied."""

    def test_returns_200(self, cliente: TestClient) -> None:
        response = cliente.get("/ready")
        assert response.status_code == 200

    def test_returns_api_envelope(self, cliente: TestClient) -> None:
        cuerpo = cliente.get("/ready").json()
        assert set(cuerpo) == CAMPOS_DEL_ENVELOPE
        assert cuerpo["success"] is True
        assert cuerpo["errors"] is None

    def test_reports_loaded_roles_and_permissions(self, cliente: TestClient) -> None:
        """The schema status reported by the `public.health` view."""
        data = cliente.get("/ready").json()["data"]
        assert data["state"] == "ok"
        assert data["roles_loaded"] == 3
        assert data["permissions_loaded"] == 14

    def test_does_not_require_authentication(self, cliente: TestClient) -> None:
        """This is a platform probe, not a business endpoint."""
        response = cliente.get("/ready")
        assert response.status_code == 200
        assert "www-authenticate" not in {clave.lower() for clave in response.headers}

    def test_queries_health_view(
        self,
        cliente: TestClient,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        cliente.get("/ready")
        assert base_de_datos.peticiones
        assert base_de_datos.peticiones[0].url.path.endswith("/health")

    def test_query_is_parameterized(
        self,
        cliente: TestClient,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        """Columns are request parameters, not concatenated into the URL path."""
        cliente.get("/ready")
        url = str(base_de_datos.peticiones[0].url)
        assert "select=roles_loaded" in url
        assert "permissions_loaded" in url

    def test_service_key_is_not_forwarded(
        self,
        cliente: TestClient,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        """CA-08: the service-role key does not handle user requests."""
        cliente.get("/ready")
        for peticion in base_de_datos.peticiones:
            assert "srv" not in peticion.headers.get("authorization", "")


class TestReadyWithoutDatabase:
    """The probe returns 503 when the database is unavailable."""

    def test_missing_view_returns_503(
        self,
        cliente: TestClient,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        """The view does not exist yet because the schema has not been applied."""
        base_de_datos.health_rows = None
        response = cliente.get("/ready")
        assert response.status_code == 503

    def test_unavailable_database_returns_503(
        self,
        cliente: TestClient,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        """Supabase is unavailable."""
        base_de_datos.caida = True
        response = cliente.get("/ready")
        assert response.status_code == 503

    def test_missing_schema_returns_503(
        self,
        cliente: TestClient,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        """The view exists, but no roles are loaded because the schema is not applied."""
        base_de_datos.health_rows = [{"roles_loaded": 0, "permissions_loaded": 0}]
        response = cliente.get("/ready")
        assert response.status_code == 503

    def test_error_returns_envelope(
        self,
        cliente: TestClient,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        """The 503 response has the same shape as any other response."""
        base_de_datos.health_rows = None
        cuerpo = cliente.get("/ready").json()
        assert set(cuerpo) == CAMPOS_DEL_ENVELOPE
        assert cuerpo["success"] is False
        assert cuerpo["data"] is None
        assert cuerpo["errors"][0]["codigo"] == "service_unavailable"

    def test_error_does_not_expose_infrastructure_details(
        self,
        cliente: TestClient,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        """An unauthenticated route does not reveal internal database details."""
        base_de_datos.caida = True
        texto = cliente.get("/ready").text
        assert "ejemplo.supabase.co" not in texto
        assert "ConnectError" not in texto


class TestHealthConfig:
    """Checks that the configuration was loaded."""

    def test_returns_200(self, cliente: TestClient) -> None:
        response = cliente.get("/health/config")
        assert response.status_code == 200

    def test_confirms_required_variables_are_set(self, cliente: TestClient) -> None:
        cuerpo = cliente.get("/health/config").json()["data"]
        assert cuerpo["supabase_url_configurada"] is True
        assert cuerpo["anon_key_configurada"] is True
        assert cuerpo["service_role_key_configurada"] is True

    def test_does_not_return_variable_values(self, cliente: TestClient) -> None:
        """The guarantee that makes this route safe to expose.

        The response body must not contain the URL, key, or JWT issuer.
        """
        cuerpo = cliente.get("/health/config").json()["data"]

        config = obtener_config_de_prueba()

        assert config.supabase_url not in str(cuerpo)
        assert config.supabase_anon_key not in str(cuerpo)
        assert config.supabase_service_role_key not in str(cuerpo)
        assert config.jwt_issuer not in str(cuerpo)

        # Nor is there a field whose name invites adding them.
        assert set(cuerpo) == {
            "state",
            "supabase_url_configurada",
            "anon_key_configurada",
            "service_role_key_configurada",
        }


def obtener_config_de_prueba() -> Config:
    """The configuration used to build the app for the test."""
    return Config(
        supabase_url="https://ejemplo.supabase.co",
        supabase_anon_key="pub",
        supabase_service_role_key="srv",
    )
