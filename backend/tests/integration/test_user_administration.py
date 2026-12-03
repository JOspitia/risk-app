"""User administration tests against local Supabase.

There are no doubles here: the account is created in real Supabase Auth, the
profile is written with the administrator's JWT (so RLS decides), and the
email is sent over real SMTP to the session mailbox.

Assertions:

 1. User creation returns 201 and the account exists in Supabase (CA-01)
    **without** exposing the temporary password from the server (CA-02).
 2. The email arrives with the credential and confirmation link, and its
    contents do not appear in logs (CA-04).
 3. The new user must change their password (CA-05).
 4. The user list includes organization members, their roles, and their status.
 5. An email address already in use returns 409 and creates nothing (CA-07,
    SP-02, SP-14); the message does not reveal whether it belongs to another
    organization (SP-03).
 6. The actor determines the organization (SP-07, CE-02), and users in another
    organization are not modified (CA-09, SP-11).
 7. Deactivetion is reversible (CA-11), and role changes take effect
    immediately (CA-12).
 8. User creation is recorded in the audit log (CA-13), and the credential can
    be resent (SP-08, SP-14).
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
    IntegrationUser,
    SupabaseAdmin,
    attempt_sign_in,
)
from .test_smtp_server import SMTPTestServer

pytestmark = pytest.mark.integration

USER_ROUTE = "/api/v1/users"


def _autorizado(token: str) -> dict[str, str]:
    """Headers for an authenticated request."""
    return {"Authorization": f"Bearer {token}"}


def _email() -> str:
    """A unique email address for each test."""
    return f"hu03-{uuid.uuid4().hex[:10]}@example.test"


def _alta(organization_id: str, email: str, role: str = "analyst") -> dict[str, str]:
    """The user-creation request body."""
    return {
        "first_name": "Luis",
        "last_name": "Ramirez",
        "second_last_name": "Osorio",
        "email": email,
        "role": role,
        "organization_id": organization_id,
    }


def _cuerpo_del_email(message: str) -> str:
    """The decoded email body.

    The message uses quoted-printable encoding, so lines are folded; parse it
    with the standard library to read the actual text.
    """
    analisado = email.message_from_string(message)
    carga = analisado.get_payload(decode=True)
    assert carga is not None
    return carga.decode("utf-8")


def _credencial_del_email(message: str) -> str:
    """The temporary credential included in the email.

    The adapter uses a fixed line for it, so extract it from the message.
    """
    for linea in _cuerpo_del_email(message).splitlines():
        if linea.startswith("Temporary password:"):
            return linea.split(":", 1)[1].strip()
    raise AssertionError("The email did not contain the temporary credential")


@pytest.fixture
def users_creados(admin: SupabaseAdmin) -> Iterator[list[str]]:
    """Clean up users created by the tests."""
    creados: list[str] = []
    yield creados
    for user_id in creados:
        admin.clean_user(user_id)


class TestUserCreation:
    """CA-01, CA-02, CA-04, CA-05, and CA-13: user creation."""

    def test_administrator_creates_a_user(
        self,
        client: TestClient,
        local_config: Config,
        test_user: Callable[..., IntegrationUser],
        users_creados: list[str],
        smtp_server: SMTPTestServer,
    ) -> None:
        """CA-01: 201 with the resource, and the account exists in Supabase.

        Verify the account by **signing in with the temporary credential**: if
        sign-in succeeds, the account exists and the credential works.

        The account is created **confirmed**: otherwise Supabase responds
        "Email not confirmed" and the emailed credential would be useless
        (HU-03 assumption 4).
        """
        administrator = test_user(role="admin")
        email = _email()

        response = client.post(
            USER_ROUTE,
            headers=_autorizado(administrator.token),
            json=_alta(administrator.organization_id, email),
        )

        assert response.status_code == 201
        body = response.json()
        assert body["success"] is True
        assert body["data"]["first_name"] == "Luis"
        assert body["data"]["last_name"] == "Ramirez"
        assert body["data"]["second_last_name"] == "Osorio"
        assert body["data"]["display_name"] == "Luis Ramirez Osorio"
        assert body["data"]["email"] == email
        assert body["data"]["role"] == "analyst"
        assert body["data"]["organization_id"] == administrator.organization_id
        assert body["data"]["active"] is True
        # CA-05: the credential is one-time and must be changed.
        assert body["data"]["must_change_password"] is True
        users_creados.append(body["data"]["id"])

        # The account exists: authenticate with the temporary credential.
        credencial = _credencial_del_email(smtp_server.latest_message())
        inicio = attempt_sign_in(
            local_config.supabase_url,
            local_config.supabase_anon_key,
            email,
            credencial,
        )
        assert inicio.status_code == 200

    def test_response_does_not_include_the_credential(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
        users_creados: list[str],
        smtp_server: SMTPTestServer,
    ) -> None:
        """CA-02: the temporary password never leaves the server.

        Check the **actual response body**: the credential received by the
        mailbox does not appear in the response, and the resource has no
        credential field.
        """
        administrator = test_user(role="admin")
        email = _email()

        response = client.post(
            USER_ROUTE,
            headers=_autorizado(administrator.token),
            json=_alta(administrator.organization_id, email),
        )

        credencial = _credencial_del_email(smtp_server.latest_message())
        assert response.status_code == 201
        assert credencial not in response.text
        assert set(response.json()["data"]) == {
            "id",
            "first_name",
            "last_name",
            "second_last_name",
            "display_name",
            "email",
            "role",
            "organization_id",
            "must_change_password",
            "active",
        }
        users_creados.append(response.json()["data"]["id"])

    def test_email_contains_the_credential_and_link(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
        users_creados: list[str],
        smtp_server: SMTPTestServer,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """CA-04: an email arrives with the credential and link.

        The email body **does not** appear in business logs: the log records
        that it was sent, not its contents.
        """
        administrator = test_user(role="admin")
        email = _email()

        with caplog.at_level(logging.INFO):
            response = client.post(
                USER_ROUTE,
                headers=_autorizado(administrator.token),
                json=_alta(administrator.organization_id, email),
            )

        assert response.status_code == 201
        users_creados.append(response.json()["data"]["id"])

        message = smtp_server.latest_message()
        body = _cuerpo_del_email(message)
        credencial = _credencial_del_email(message)
        assert credencial in body
        assert "type=recovery" in body

        registros = "\n".join(registro.getMessage() for registro in caplog.records)
        assert credencial not in registros
        assert "type=recovery" not in registros

    def test_user_creation_is_recorded_in_the_audit_log(
        self,
        client: TestClient,
        admin: SupabaseAdmin,
        test_user: Callable[..., IntegrationUser],
        users_creados: list[str],
    ) -> None:
        """CA-13: the audit log records the actor, action, and affected user."""
        administrator = test_user(role="admin")
        email = _email()

        response = client.post(
            USER_ROUTE,
            headers=_autorizado(administrator.token),
            json=_alta(administrator.organization_id, email),
        )
        assert response.status_code == 201
        user_id = response.json()["data"]["id"]
        users_creados.append(user_id)

        eventos = admin.rows("audit_log", {"entity_id": f"eq.{user_id}"})
        assert len(eventos) == 1
        evento = eventos[0]
        assert evento["action"] == "user.created"
        assert evento["entity"] == "user"
        assert evento["user_id"] == administrator.id
        assert evento["entity_id"] == user_id


class TestUserListing:
    """Capability 4: list the organization's users."""

    def test_administrator_lists_the_organizations_users(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """The list includes members, their roles, and their status."""
        administrator = test_user(role="admin")
        miembro = test_user(
            role="analyst",
            organization_id=administrator.organization_id,
        )
        other = test_user(role="auditor")

        response = client.get(USER_ROUTE, headers=_autorizado(administrator.token))

        assert response.status_code == 200
        users = response.json()["data"]
        ids = [user["id"] for user in users]
        assert miembro.id in ids
        assert administrator.id in ids
        # A user from another organization is not returned.
        assert other.id not in ids

        encontrado = next(user for user in users if user["id"] == miembro.id)
        assert encontrado["role"] == "analyst"
        assert encontrado["active"] is True
        assert encontrado["must_change_password"] is False


class TestDuplicateEmail:
    """CA-07, SP-02, SP-03, and SP-14: an email address that is already in use."""

    def test_duplicate_email_returns_409_without_creating_a_user(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
        users_creados: list[str],
    ) -> None:
        """CA-07: 409, and the second user is not created."""
        administrator = test_user(role="admin")
        email = _email()

        first = client.post(
            USER_ROUTE,
            headers=_autorizado(administrator.token),
            json=_alta(administrator.organization_id, email),
        )
        assert first.status_code == 201
        users_creados.append(first.json()["data"]["id"])

        second = client.post(
            USER_ROUTE,
            headers=_autorizado(administrator.token),
            json=_alta(administrator.organization_id, email),
        )

        assert second.status_code == 409
        assert second.json()["errors"][0]["codigo"] == "duplicate_email"
        assert second.json()["data"] is None

        listado = client.get(USER_ROUTE, headers=_autorizado(administrator.token))
        con_ese_email = [
            user for user in listado.json()["data"] if user["email"] == email
        ]
        assert len(con_ese_email) == 1

    def test_email_from_another_organization_returns_409_without_revealing_it(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
        users_creados: list[str],
    ) -> None:
        """SP-03: the message is the same and does not reveal the organization.

        If the message differed, an administrator could learn that the email
        exists in another organization, leaking the user directory.
        """
        administrator = test_user(role="admin")
        other = test_user(role="admin")
        email = _email()

        first = client.post(
            USER_ROUTE,
            headers=_autorizado(administrator.token),
            json=_alta(administrator.organization_id, email),
        )
        assert first.status_code == 201
        users_creados.append(first.json()["data"]["id"])

        second = client.post(
            USER_ROUTE,
            headers=_autorizado(other.token),
            json=_alta(other.organization_id, email),
        )

        assert second.status_code == 409
        message = second.json()["message"]
        assert "otra" not in message.lower()


class TestActorOrganization:
    """SP-07 and CE-02: the actor determines the organization."""

    def test_request_cannot_create_a_user_in_another_organization(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """The request body cannot create a user in another organization."""
        administrator = test_user(role="admin")
        other = test_user(role="admin")

        response = client.post(
            USER_ROUTE,
            headers=_autorizado(administrator.token),
            json=_alta(other.organization_id, _email()),
        )

        assert response.status_code == 403
        assert response.json()["errors"][0]["codigo"] == "forbidden"


class TestStatusAndRoleChanges:
    """CA-11 and CA-12: deactivate, reactivate, and change the role."""

    def test_deactivated_user_can_sign_in_again_after_reactivation(
        self,
        client: TestClient,
        admin: SupabaseAdmin,
        local_config: Config,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """CA-11: deactivation is reversible and does not delete anything.

        Deactivation is **not** deletion: the profile row and its data remain,
        and the user can sign in again after reactivation.
        """
        administrator = test_user(role="admin")
        miembro = test_user(
            role="analyst",
            organization_id=administrator.organization_id,
        )

        deactivation = client.patch(
            f"{USER_ROUTE}/{miembro.id}",
            headers=_autorizado(administrator.token),
            json={"active": False},
        )
        assert deactivation.status_code == 200
        assert deactivation.json()["data"]["active"] is False

        # The deactivated user cannot sign in.
        bloqueado = attempt_sign_in(
            local_config.supabase_url,
            local_config.supabase_anon_key,
            miembro.email,
        )
        assert bloqueado.status_code != 200

        reactivation = client.patch(
            f"{USER_ROUTE}/{miembro.id}",
            headers=_autorizado(administrator.token),
            json={"active": True},
        )
        assert reactivation.status_code == 200
        assert reactivation.json()["data"]["active"] is True
        # The profile row and its data remain: deactivation is a status
        # flag, not a deletion.
        rows = admin.rows("profiles", {"id": f"eq.{miembro.id}"})
        assert len(rows) == 1
        assert rows[0]["first_name"] == "Ana"

        inicio = attempt_sign_in(
            local_config.supabase_url,
            local_config.supabase_anon_key,
            miembro.email,
        )
        assert inicio.status_code == 200

    def test_role_change_takes_effect_immediately(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """CA-12: the user can no longer analyze on the next request.

        Permissions are resolved on each request, without caching: the same
        token no longer has the permission on the next request.
        """
        administrator = test_user(role="admin")
        miembro = test_user(
            role="analyst",
            organization_id=administrator.organization_id,
        )

        antes = client.get("/api/v1/permissions", headers=_autorizado(miembro.token))
        assert "documents.analyze" in antes.json()["data"]["permissions"]

        cambio = client.patch(
            f"{USER_ROUTE}/{miembro.id}",
            headers=_autorizado(administrator.token),
            json={"role": "auditor"},
        )
        assert cambio.status_code == 200
        assert cambio.json()["data"]["role"] == "auditor"

        despues = client.get("/api/v1/permissions", headers=_autorizado(miembro.token))
        assert "documents.analyze" not in despues.json()["data"]["permissions"]


class TestCredentialResend:
    """SP-08 and SP-14: recovery when the email did not arrive."""

    def test_credential_can_be_resent(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
        users_creados: list[str],
        smtp_server: SMTPTestServer,
    ) -> None:
        """The credential is regenerated and sent again.

        The previous credential stops working; this is what makes a
        single-use credential safe (EC-06).
        """
        administrator = test_user(role="admin")
        email = _email()

        alta = client.post(
            USER_ROUTE,
            headers=_autorizado(administrator.token),
            json=_alta(administrator.organization_id, email),
        )
        assert alta.status_code == 201
        user_id = alta.json()["data"]["id"]
        users_creados.append(user_id)
        first = _credencial_del_email(smtp_server.latest_message())

        reenvio = client.post(
            f"{USER_ROUTE}/{user_id}/credentials",
            headers=_autorizado(administrator.token),
        )

        assert reenvio.status_code == 200
        assert reenvio.json()["data"]["must_change_password"] is True
        second = _credencial_del_email(smtp_server.latest_message())
        assert second != first


class TestUnconfirmedAccount:
    """SP-13: the UI explains "Email not confirmed."""

    def test_unconfirmed_account_returns_email_not_confirmed(
        self,
        admin: SupabaseAdmin,
        local_config: Config,
    ) -> None:
        """The Auth contract that the interface translates.

        An unconfirmed account responds with ``email_not_confirmed``: the
        credential is valid, but the email still needs confirmation. The
        interface explains this and tells the user to check their email.

        HU-03 user creation makes the account **confirmed** (assumption 4), so
        this test fixes behavior the interface must translate, not a response
        from our endpoint.
        """
        email = _email()
        user_id = admin.create_user(email, "ClaveSegura123!", confirm=False)

        response = attempt_sign_in(
            local_config.supabase_url,
            local_config.supabase_anon_key,
            email,
        )

        assert response.status_code == 400
        assert response.json()["error_code"] == "email_not_confirmed"
        admin.clean_user(user_id)
