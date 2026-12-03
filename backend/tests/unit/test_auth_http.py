"""Tests for the HTTP authentication layer.

The protected route must reject **every** invalid token with 401, never 500.
The response envelope must be identical for success and error responses.

The database is a fake (see `conftest.py`), but the repository, row mapping,
and queries run for real. These tests verify endpoint behavior, not a mocked
use case.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.adapters.http.middleware import AUTHORIZATION_HEADER_ANOMALY_ACTION

from .conftest import BaseDeDatosFalsa

pytestmark = pytest.mark.unit

CAMPOS_DEL_ENVELOPE = {"success", "message", "data", "errors", "timestamp"}


class TestProtectedRoute:
    """`GET /api/v1/auth/me` without a valid credential."""

    def test_missing_token_returns_401(self, cliente: TestClient) -> None:
        response = cliente.get("/api/v1/auth/me")
        assert response.status_code == 401

    def test_missing_token_uses_unauthenticated_error_code(self, cliente: TestClient) -> None:
        cuerpo = cliente.get("/api/v1/auth/me").json()
        assert cuerpo["errors"][0]["codigo"] == "unauthenticated"

    def test_malformed_token_returns_401(self, cliente: TestClient) -> None:
        response = cliente.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
        assert response.status_code == 401

    def test_tampered_signature_returns_401(self, cliente: TestClient) -> None:
        token = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0.aaaa"
        response = cliente.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401

    def test_missing_bearer_prefix_returns_401(self, cliente: TestClient) -> None:
        """CE-02: the backend does not guess the header format."""
        response = cliente.get("/api/v1/auth/me", headers={"Authorization": "un-token-cualquiera"})
        assert response.status_code == 401

    def test_bearer_without_token_returns_401(self, cliente: TestClient) -> None:
        """CE-01: `Authorization: Bearer` with no token."""
        response = cliente.get("/api/v1/auth/me", headers={"Authorization": "Bearer"})
        assert response.status_code == 401

    def test_bearer_with_whitespace_returns_401(self, cliente: TestClient) -> None:
        """CE-03: trim the token; return 401 if it remains invalid."""
        response = cliente.get("/api/v1/auth/me", headers={"Authorization": "Bearer   "})
        assert response.status_code == 401

    def test_token_in_request_body_is_ignored(self, cliente: TestClient) -> None:
        """CE-05: read the token only from the header."""
        response = cliente.post("/api/v1/auth/me", json={"token": "algo"})
        assert response.status_code == 405

    def test_token_in_query_string_is_ignored(self, cliente: TestClient) -> None:
        response = cliente.get("/api/v1/auth/me?access_token=algo")
        assert response.status_code == 401

    def test_invalid_token_never_returns_500(self, cliente: TestClient) -> None:
        response = cliente.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
        assert response.status_code != 500


class TestValidToken:
    """`GET /api/v1/auth/me` with a valid credential."""

    def test_valid_token_returns_200(self, cliente: TestClient, token_de_prueba: Any) -> None:
        response = cliente.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        )
        assert response.status_code == 200

    def test_profile_is_in_the_response_envelope(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        cuerpo = cliente.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        ).json()
        assert cuerpo["success"] is True
        assert cuerpo["errors"] is None
        assert cuerpo["data"]["first_name"] == "Ana"
        assert cuerpo["data"]["last_name"] == "Restrepo"
        assert cuerpo["data"]["role"] == "analista"
        assert cuerpo["data"]["organization_id"] == "c41a0000-0000-4000-8000-000000000001"
        assert cuerpo["data"]["must_change_password"] is False

    def test_response_envelope_has_five_fields(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        cuerpo = cliente.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        ).json()
        assert set(cuerpo) == CAMPOS_DEL_ENVELOPE

    def test_response_does_not_expose_sensitive_data(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        """CA-07: exclude `auth.users`, hashes, refresh tokens, and service keys."""
        response = cliente.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        )
        texto = response.text
        for forbidden in ("password_hash", "refresh_token", "service_role", "auth.users"):
            assert forbidden not in texto
        assert set(response.json()["data"]) == {
            "id",
            "first_name",
            "last_name",
            "second_last_name",
            "display_name",
            "role",
            "organization_id",
            "must_change_password",
        }

    def test_user_token_is_forwarded_to_the_database(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        """Propagate the user's JWT so RLS can filter the query."""
        token = token_de_prueba()
        cliente.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        requests_with_token = [
            request for request in base_de_datos.peticiones if request.headers.get("authorization")
        ]
        assert requests_with_token
        for request in requests_with_token:
            assert request.headers["authorization"] == f"Bearer {token}"

    def test_service_key_is_not_forwarded(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        """CA-08: the service key does not handle user requests."""
        cliente.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_de_prueba()}"})
        for peticion in base_de_datos.peticiones:
            assert "srv" not in peticion.headers.get("authorization", "")


class TestMissingProfile:
    """SP-07: a valid token without a row in `perfiles`."""

    def test_missing_profile_returns_403(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        base_de_datos.profile = None
        response = cliente.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        )
        assert response.status_code == 403

    def test_missing_profile_uses_profile_not_found_code(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        base_de_datos.profile = None
        cuerpo = cliente.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        ).json()
        assert cuerpo["errors"][0]["codigo"] == "profile_not_found"


class TestRevokedSession:
    """A token from a revoked session stops working."""

    def test_request_returns_401(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        base_de_datos.sesiones_revocadas = [
            {
                "session_id": "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd",
                "usuario_id": "3ad2a179-04be-4023-86ff-9bfb0660adf7",
                "revocado_en": "2026-11-27T12:00:00+00:00",
                "expira_en": "2099-01-01T00:00:00+00:00",
            }
        ]
        response = cliente.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        )
        assert response.status_code == 401


class TestSignOut:
    """`POST /api/v1/auth/logout`."""

    def test_sign_out_returns_200(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        response = cliente.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        )
        assert response.status_code == 200

    def test_revokes_the_token_session(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        response = cliente.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        ).json()
        assert set(response["data"]) == {"session_id", "revoked"}
        assert response["data"]["revoked"] is True
        assert len(base_de_datos.revocaciones) == 1
        assert (
            base_de_datos.revocaciones[0]["p_session_id"] == "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd"
        )

    def test_sign_out_records_audit_event(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        cliente.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        )
        assert len(base_de_datos.audit) == 1
        assert base_de_datos.audit[0]["action"] == "session.signed_out"
        assert base_de_datos.audit[0]["user_id"] == ("3ad2a179-04be-4023-86ff-9bfb0660adf7")

    def test_sign_out_does_not_require_a_body(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        """CE-06: signing out does not require a request body."""
        response = cliente.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        )
        assert response.status_code == 200

    def test_missing_token_returns_401(self, cliente: TestClient) -> None:
        assert cliente.post("/api/v1/auth/logout").status_code == 401


class TestPasswordChangeConfirmation:
    """`POST /api/v1/auth/change-password`.

    The endpoint **does not change the password**: Supabase Auth owns the
    credential (ADR-05), and the frontend changes it with
    `supabase.auth.updateUser`. This endpoint clears
    `perfiles.debe_cambiar_contrasena` and records the event.
    """

    def test_password_change_confirmation_returns_200(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        response = cliente.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        )
        assert response.status_code == 200

    def test_password_change_returns_api_envelope(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        cuerpo = cliente.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        ).json()
        assert set(cuerpo) == CAMPOS_DEL_ENVELOPE
        assert cuerpo["success"] is True
        assert cuerpo["errors"] is None
        assert cuerpo["data"]["confirmed"] is True
        assert cuerpo["data"]["user_id"] == "3ad2a179-04be-4023-86ff-9bfb0660adf7"

    def test_password_change_clears_authenticated_user_flag(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        """Write only to the authenticated user's row."""
        cliente.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        )
        assert len(base_de_datos.cambios_de_perfil) == 1
        cambio = base_de_datos.cambios_de_perfil[0]
        assert cambio["cuerpo"] == {"must_change_password": False}
        assert cambio["filtros"] == {"id": "eq.3ad2a179-04be-4023-86ff-9bfb0660adf7"}

    def test_password_change_records_audit_event(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        cliente.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        )
        assert len(base_de_datos.audit) == 1
        assert base_de_datos.audit[0]["action"] == "profile.password_change_confirmed"
        assert base_de_datos.audit[0]["user_id"] == ("3ad2a179-04be-4023-86ff-9bfb0660adf7")

    def test_endpoint_has_no_request_body(self, cliente: TestClient) -> None:
        """The new password is never sent to the backend.

        Supabase Auth owns the credential (ADR-05): the frontend changes it
        with `updateUser` and then confirms it here. Accepting a request body
        could allow someone to send the new password through the API.
        """
        operacion = cliente.get("/openapi.json").json()["paths"]["/api/v1/auth/change-password"][
            "post"
        ]
        assert "requestBody" not in operacion

    def test_password_change_without_token_returns_401(self, cliente: TestClient) -> None:
        assert cliente.post("/api/v1/auth/change-password").status_code == 401

    def test_password_change_with_invalid_token_returns_401(self, cliente: TestClient) -> None:
        response = cliente.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": "Bearer not-a-jwt"},
        )
        assert response.status_code == 401

    def test_password_change_without_profile_returns_403(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        """SP-07: without a `perfiles` row, there is no flag to clear."""
        base_de_datos.profile = None
        response = cliente.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {token_de_prueba()}"},
        )
        assert response.status_code == 403
        assert response.json()["errors"][0]["codigo"] == "profile_not_found"


class TestNoLoginEndpoint:
    """CA-03: the backend does not issue tokens."""

    def test_login_endpoint_does_not_exist(self, cliente: TestClient) -> None:
        response = cliente.post("/api/v1/auth/login", json={})
        assert response.status_code == 404

    def test_no_endpoint_issues_tokens(self, cliente: TestClient) -> None:
        rutas = cliente.get("/openapi.json").json()["paths"]
        assert "/api/v1/auth/login" not in rutas
        for metodo in rutas:
            assert "login" not in metodo, f"Unexpected route: {metodo}"
            assert "token" not in metodo, f"Unexpected route: {metodo}"


class TestRepeatedAuthorizationHeader:
    """CE-07: use the first header and record the anomaly in the audit log."""

    def test_uses_first_authorization_token(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
    ) -> None:
        primero = token_de_prueba()
        segundo = token_de_prueba(session_id="otro-sesion")
        response = cliente.get(
            "/api/v1/auth/me",
            headers=[
                ("Authorization", f"Bearer {primero}"),
                ("Authorization", f"Bearer {segundo}"),
            ],
        )
        assert response.status_code == 200

    def test_records_repeated_authorization_header(
        self,
        cliente: TestClient,
        token_de_prueba: Any,
        base_de_datos: BaseDeDatosFalsa,
    ) -> None:
        primero = token_de_prueba()
        cliente.get(
            "/api/v1/auth/me",
            headers=[("Authorization", f"Bearer {primero}"), ("Authorization", "Bearer otro")],
        )
        acciones = [evento["action"] for evento in base_de_datos.audit]
        assert AUTHORIZATION_HEADER_ANOMALY_ACTION in acciones
