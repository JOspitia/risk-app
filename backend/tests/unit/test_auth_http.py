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

from .conftest import FakeDatabase

pytestmark = pytest.mark.unit

ENVELOPE_FIELDS = {"success", "message", "data", "errors", "timestamp"}


class TestProtectedRoute:
    """`GET /api/v1/auth/me` without a valid credential."""

    def test_missing_token_returns_401(self, client: TestClient) -> None:
        response = client.get("/api/v1/auth/me")
        assert response.status_code == 401

    def test_missing_token_uses_unauthenticated_error_code(self, client: TestClient) -> None:
        body = client.get("/api/v1/auth/me").json()
        assert body["errors"][0]["code"] == "unauthenticated"

    def test_malformed_token_returns_401(self, client: TestClient) -> None:
        response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
        assert response.status_code == 401

    def test_tampered_signature_returns_401(self, client: TestClient) -> None:
        token = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0.aaaa"
        response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401

    def test_missing_bearer_prefix_returns_401(self, client: TestClient) -> None:
        """CE-02: the backend does not guess the header format."""
        response = client.get("/api/v1/auth/me", headers={"Authorization": "any-token-at-all"})
        assert response.status_code == 401

    def test_bearer_without_token_returns_401(self, client: TestClient) -> None:
        """CE-01: `Authorization: Bearer` with no token."""
        response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer"})
        assert response.status_code == 401

    def test_bearer_with_whitespace_returns_401(self, client: TestClient) -> None:
        """CE-03: trim the token; return 401 if it remains invalid."""
        response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer   "})
        assert response.status_code == 401

    def test_token_in_request_body_is_ignored(self, client: TestClient) -> None:
        """CE-05: read the token only from the header."""
        response = client.post("/api/v1/auth/me", json={"token": "something"})
        assert response.status_code == 405

    def test_token_in_query_string_is_ignored(self, client: TestClient) -> None:
        response = client.get("/api/v1/auth/me?access_token=something")
        assert response.status_code == 401

    def test_invalid_token_never_returns_500(self, client: TestClient) -> None:
        response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
        assert response.status_code != 500


class TestValidToken:
    """`GET /api/v1/auth/me` with a valid credential."""

    def test_valid_token_returns_200(self, client: TestClient, test_token: Any) -> None:
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {test_token()}"},
        )
        assert response.status_code == 200

    def test_profile_is_in_the_response_envelope(
        self,
        client: TestClient,
        test_token: Any,
    ) -> None:
        body = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {test_token()}"},
        ).json()
        assert body["success"] is True
        assert body["errors"] is None
        assert body["data"]["first_name"] == "Ana"
        assert body["data"]["last_name"] == "Restrepo"
        assert body["data"]["role"] == "analyst"
        assert body["data"]["organization_id"] == "c41a0000-0000-4000-8000-000000000001"
        assert body["data"]["must_change_password"] is False

    @pytest.mark.parametrize("visible", [True, False])
    def test_returns_name_only_for_the_selected_organization(
        self, client: TestClient, test_token: Any, database: FakeDatabase, visible: bool
    ) -> None:
        selected_id = "c41a0000-0000-4000-8000-000000000002"
        assert database.membership is not None
        database.membership["organization_id"] = selected_id
        database.organizations["c41a0000-0000-4000-8000-000000000001"] = "Other team"
        if visible:
            database.organizations[selected_id] = "Synthetic team"
        token = test_token()
        response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        assert response.json()["data"]["organization_id"] == selected_id
        assert response.json()["data"]["organization_name"] == (
            "Synthetic team" if visible else None
        )
        assert "Other team" not in response.text
        [lookup] = [r for r in database.requests if r.url.path.endswith("/organizations")]
        assert lookup.url.params["id"] == f"eq.{selected_id}"
        assert lookup.headers["authorization"] == f"Bearer {token}"

    def test_response_envelope_has_five_fields(
        self,
        client: TestClient,
        test_token: Any,
    ) -> None:
        body = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {test_token()}"},
        ).json()
        assert set(body) == ENVELOPE_FIELDS

    def test_response_does_not_expose_sensitive_data(
        self,
        client: TestClient,
        test_token: Any,
    ) -> None:
        """CA-07: exclude `auth.users`, hashes, refresh tokens, and service keys."""
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {test_token()}"},
        )
        text = response.text
        for forbidden in ("password_hash", "refresh_token", "service_role", "auth.users"):
            assert forbidden not in text
        assert set(response.json()["data"]) == {
            "id",
            "first_name",
            "last_name",
            "second_last_name",
            "display_name",
            "role",
            "organization_id",
            "organization_name",
            "must_change_password",
        }

    def test_user_token_is_forwarded_to_the_database(
        self,
        client: TestClient,
        test_token: Any,
        database: FakeDatabase,
    ) -> None:
        """Propagate the user's JWT so RLS can filter the query."""
        token = test_token()
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        requests_with_token = [
            request for request in database.requests if request.headers.get("authorization")
        ]
        assert requests_with_token
        for request in requests_with_token:
            assert request.headers["authorization"] == f"Bearer {token}"

    def test_service_key_is_not_forwarded(
        self,
        client: TestClient,
        test_token: Any,
        database: FakeDatabase,
    ) -> None:
        """CA-08: the service key does not handle user requests."""
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {test_token()}"})
        for request in database.requests:
            assert "srv" not in request.headers.get("authorization", "")


class TestMissingProfile:
    """SP-07: a valid token without a row in `profiles`."""

    def test_missing_profile_returns_403(
        self,
        client: TestClient,
        test_token: Any,
        database: FakeDatabase,
    ) -> None:
        database.profile = None
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {test_token()}"},
        )
        assert response.status_code == 403

    def test_missing_profile_uses_profile_not_found_code(
        self,
        client: TestClient,
        test_token: Any,
        database: FakeDatabase,
    ) -> None:
        database.profile = None
        body = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {test_token()}"},
        ).json()
        assert body["errors"][0]["code"] == "profile_not_found"


class TestRevokedSession:
    """A token from a revoked session stops working."""

    def test_request_returns_401(
        self,
        client: TestClient,
        test_token: Any,
        database: FakeDatabase,
    ) -> None:
        database.revoked_sessions = [
            {
                "session_id": "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd",
                "user_id": "3ad2a179-04be-4023-86ff-9bfb0660adf7",
                "revoked_at": "2026-11-27T12:00:00+00:00",
                "expires_at": "2099-01-01T00:00:00+00:00",
            }
        ]
        response = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {test_token()}"},
        )
        assert response.status_code == 401


class TestSignOut:
    """`POST /api/v1/auth/logout`."""

    def test_sign_out_returns_200(
        self,
        client: TestClient,
        test_token: Any,
    ) -> None:
        response = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {test_token()}"},
        )
        assert response.status_code == 200

    def test_revokes_the_token_session(
        self,
        client: TestClient,
        test_token: Any,
        database: FakeDatabase,
    ) -> None:
        response = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {test_token()}"},
        ).json()
        assert set(response["data"]) == {"session_id", "revoked"}
        assert response["data"]["revoked"] is True
        assert len(database.revocations) == 1
        assert database.revocations[0]["p_session_id"] == "e5f0cc4f-024f-4b97-aae6-3764ccc4c0cd"

    def test_sign_out_records_audit_event(
        self,
        client: TestClient,
        test_token: Any,
        database: FakeDatabase,
    ) -> None:
        client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {test_token()}"},
        )
        assert len(database.audit) == 1
        assert database.audit[0]["action"] == "session.signed_out"
        assert database.audit[0]["user_id"] == ("3ad2a179-04be-4023-86ff-9bfb0660adf7")

    def test_sign_out_does_not_require_a_body(
        self,
        client: TestClient,
        test_token: Any,
    ) -> None:
        """CE-06: signing out does not require a request body."""
        response = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {test_token()}"},
        )
        assert response.status_code == 200

    def test_missing_token_returns_401(self, client: TestClient) -> None:
        assert client.post("/api/v1/auth/logout").status_code == 401


class TestPasswordChangeConfirmation:
    """`POST /api/v1/auth/change-password`.

    The endpoint **does not change the password**: Supabase Auth owns the
    credential (ADR-05), and the frontend changes it with
    `supabase.auth.updateUser`. This endpoint clears
    `profiles.must_change_password` and records the event.
    """

    def test_password_change_confirmation_returns_200(
        self,
        client: TestClient,
        test_token: Any,
    ) -> None:
        response = client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {test_token()}"},
        )
        assert response.status_code == 200

    def test_password_change_returns_api_envelope(
        self,
        client: TestClient,
        test_token: Any,
    ) -> None:
        body = client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {test_token()}"},
        ).json()
        assert set(body) == ENVELOPE_FIELDS
        assert body["success"] is True
        assert body["errors"] is None
        assert body["data"]["confirmed"] is True
        assert body["data"]["user_id"] == "3ad2a179-04be-4023-86ff-9bfb0660adf7"

    def test_password_change_clears_authenticated_user_flag(
        self,
        client: TestClient,
        test_token: Any,
        database: FakeDatabase,
    ) -> None:
        """Write only to the authenticated user's row."""
        client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {test_token()}"},
        )
        assert len(database.profile_changes) == 1
        change = database.profile_changes[0]
        assert change["body"] == {"must_change_password": False}
        assert change["filters"] == {"id": "eq.3ad2a179-04be-4023-86ff-9bfb0660adf7"}

    def test_password_change_records_audit_event(
        self,
        client: TestClient,
        test_token: Any,
        database: FakeDatabase,
    ) -> None:
        client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {test_token()}"},
        )
        assert len(database.audit) == 1
        assert database.audit[0]["action"] == "profile.password_change_confirmed"
        assert database.audit[0]["user_id"] == ("3ad2a179-04be-4023-86ff-9bfb0660adf7")

    def test_endpoint_has_no_request_body(self, client: TestClient) -> None:
        """The new password is never sent to the backend.

        Supabase Auth owns the credential (ADR-05): the frontend changes it
        with `updateUser` and then confirms it here. Accepting a request body
        could allow someone to send the new password through the API.
        """
        operation = client.get("/openapi.json").json()["paths"]["/api/v1/auth/change-password"][
            "post"
        ]
        assert "requestBody" not in operation

    def test_password_change_without_token_returns_401(self, client: TestClient) -> None:
        assert client.post("/api/v1/auth/change-password").status_code == 401

    def test_password_change_with_invalid_token_returns_401(self, client: TestClient) -> None:
        response = client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": "Bearer not-a-jwt"},
        )
        assert response.status_code == 401

    def test_password_change_without_profile_returns_403(
        self,
        client: TestClient,
        test_token: Any,
        database: FakeDatabase,
    ) -> None:
        """SP-07: without a `profiles` row, there is no flag to clear."""
        database.profile = None
        response = client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {test_token()}"},
        )
        assert response.status_code == 403
        assert response.json()["errors"][0]["code"] == "profile_not_found"


class TestNoLoginEndpoint:
    """CA-03: the backend does not issue tokens."""

    def test_login_endpoint_does_not_exist(self, client: TestClient) -> None:
        response = client.post("/api/v1/auth/login", json={})
        assert response.status_code == 404

    def test_no_endpoint_issues_tokens(self, client: TestClient) -> None:
        routes = client.get("/openapi.json").json()["paths"]
        assert "/api/v1/auth/login" not in routes
        for route in routes:
            assert "login" not in route, f"Unexpected route: {route}"
            assert "token" not in route, f"Unexpected route: {route}"


class TestRepeatedAuthorizationHeader:
    """CE-07: use the first header and record the anomaly in the audit log."""

    def test_uses_first_authorization_token(
        self,
        client: TestClient,
        test_token: Any,
    ) -> None:
        first = test_token()
        second = test_token(session_id="another-session")
        response = client.get(
            "/api/v1/auth/me",
            headers=[
                ("Authorization", f"Bearer {first}"),
                ("Authorization", f"Bearer {second}"),
            ],
        )
        assert response.status_code == 200

    def test_records_repeated_authorization_header(
        self,
        client: TestClient,
        test_token: Any,
        database: FakeDatabase,
    ) -> None:
        first = test_token()
        client.get(
            "/api/v1/auth/me",
            headers=[("Authorization", f"Bearer {first}"), ("Authorization", "Bearer another")],
        )
        actions = [event["action"] for event in database.audit]
        assert AUTHORIZATION_HEADER_ANOMALY_ACTION in actions
