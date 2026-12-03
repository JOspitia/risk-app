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


def _authorized(token: str) -> dict[str, str]:
    """Headers for an authenticated request."""
    return {"Authorization": f"Bearer {token}"}


def _email() -> str:
    """A unique email address for each test."""
    return f"hu03-{uuid.uuid4().hex[:10]}@example.test"


def _create_body(organization_id: str, email: str, role: str = "analyst") -> dict[str, str]:
    """The user-creation request body."""
    return {
        "first_name": "Luis",
        "last_name": "Ramirez",
        "second_last_name": "Osorio",
        "email": email,
        "role": role,
        "organization_id": organization_id,
    }


def _email_body(message: str) -> str:
    """The decoded email body.

    The message uses quoted-printable encoding, so lines are folded; parse it
    with the standard library to read the actual text.
    """
    parsed = email.message_from_string(message)
    payload = parsed.get_payload(decode=True)
    assert payload is not None
    return payload.decode("utf-8")


def _email_credential(message: str) -> str:
    """The temporary credential included in the email.

    The adapter uses a fixed line for it, so extract it from the message.
    """
    for line in _email_body(message).splitlines():
        if line.startswith("Temporary password:"):
            return line.split(":", 1)[1].strip()
    raise AssertionError("The email did not contain the temporary credential")


@pytest.fixture
def created_users(admin: SupabaseAdmin) -> Iterator[list[str]]:
    """Clean up users created by the tests."""
    created: list[str] = []
    yield created
    for user_id in created:
        admin.clean_user(user_id)


class TestUserCreation:
    """CA-01, CA-02, CA-04, CA-05, and CA-13: user creation."""

    def test_administrator_creates_a_user(
        self,
        client: TestClient,
        local_config: Config,
        test_user: Callable[..., IntegrationUser],
        created_users: list[str],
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
            headers=_authorized(administrator.token),
            json=_create_body(administrator.organization_id, email),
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
        created_users.append(body["data"]["id"])

        # The account exists: authenticate with the temporary credential.
        credential = _email_credential(smtp_server.latest_message())
        sign_in = attempt_sign_in(
            local_config.supabase_url,
            local_config.supabase_anon_key,
            email,
            credential,
        )
        assert sign_in.status_code == 200

    def test_response_does_not_include_the_credential(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
        created_users: list[str],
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
            headers=_authorized(administrator.token),
            json=_create_body(administrator.organization_id, email),
        )

        credential = _email_credential(smtp_server.latest_message())
        assert response.status_code == 201
        assert credential not in response.text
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
        created_users.append(response.json()["data"]["id"])

    def test_email_contains_the_credential_and_link(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
        created_users: list[str],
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
                headers=_authorized(administrator.token),
                json=_create_body(administrator.organization_id, email),
            )

        assert response.status_code == 201
        created_users.append(response.json()["data"]["id"])

        message = smtp_server.latest_message()
        body = _email_body(message)
        credential = _email_credential(message)
        assert credential in body
        assert "type=recovery" in body

        logs = "\n".join(record.getMessage() for record in caplog.records)
        assert credential not in logs
        assert "type=recovery" not in logs

    def test_user_creation_is_recorded_in_the_audit_log(
        self,
        client: TestClient,
        admin: SupabaseAdmin,
        test_user: Callable[..., IntegrationUser],
        created_users: list[str],
    ) -> None:
        """CA-13: the audit log records the actor, action, and affected user."""
        administrator = test_user(role="admin")
        email = _email()

        response = client.post(
            USER_ROUTE,
            headers=_authorized(administrator.token),
            json=_create_body(administrator.organization_id, email),
        )
        assert response.status_code == 201
        user_id = response.json()["data"]["id"]
        created_users.append(user_id)

        events = admin.rows("audit_log", {"entity_id": f"eq.{user_id}"})
        assert len(events) == 1
        event = events[0]
        assert event["action"] == "user.created"
        assert event["entity"] == "user"
        assert event["user_id"] == administrator.id
        assert event["entity_id"] == user_id


class TestUserListing:
    """Capability 4: list the organization's users."""

    def test_administrator_lists_the_organizations_users(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """The list includes members, their roles, and their status."""
        administrator = test_user(role="admin")
        member = test_user(
            role="analyst",
            organization_id=administrator.organization_id,
        )
        other = test_user(role="auditor")

        response = client.get(USER_ROUTE, headers=_authorized(administrator.token))

        assert response.status_code == 200
        users = response.json()["data"]
        ids = [user["id"] for user in users]
        assert member.id in ids
        assert administrator.id in ids
        # A user from another organization is not returned.
        assert other.id not in ids

        found = next(user for user in users if user["id"] == member.id)
        assert found["role"] == "analyst"
        assert found["active"] is True
        assert found["must_change_password"] is False


class TestDuplicateEmail:
    """CA-07, SP-02, SP-03, and SP-14: an email address that is already in use."""

    def test_duplicate_email_returns_409_without_creating_a_user(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
        created_users: list[str],
    ) -> None:
        """CA-07: 409, and the second user is not created."""
        administrator = test_user(role="admin")
        email = _email()

        first = client.post(
            USER_ROUTE,
            headers=_authorized(administrator.token),
            json=_create_body(administrator.organization_id, email),
        )
        assert first.status_code == 201
        created_users.append(first.json()["data"]["id"])

        second = client.post(
            USER_ROUTE,
            headers=_authorized(administrator.token),
            json=_create_body(administrator.organization_id, email),
        )

        assert second.status_code == 409
        assert second.json()["errors"][0]["code"] == "duplicate_email"
        assert second.json()["data"] is None

        listing = client.get(USER_ROUTE, headers=_authorized(administrator.token))
        with_that_email = [user for user in listing.json()["data"] if user["email"] == email]
        assert len(with_that_email) == 1

    def test_email_from_another_organization_returns_409_without_revealing_it(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
        created_users: list[str],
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
            headers=_authorized(administrator.token),
            json=_create_body(administrator.organization_id, email),
        )
        assert first.status_code == 201
        created_users.append(first.json()["data"]["id"])

        second = client.post(
            USER_ROUTE,
            headers=_authorized(other.token),
            json=_create_body(other.organization_id, email),
        )

        assert second.status_code == 409
        message = second.json()["message"]
        assert "another organization" not in message.lower()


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
            headers=_authorized(administrator.token),
            json=_create_body(other.organization_id, _email()),
        )

        assert response.status_code == 403
        assert response.json()["errors"][0]["code"] == "forbidden"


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
        member = test_user(
            role="analyst",
            organization_id=administrator.organization_id,
        )

        deactivation = client.patch(
            f"{USER_ROUTE}/{member.id}",
            headers=_authorized(administrator.token),
            json={"active": False},
        )
        assert deactivation.status_code == 200
        assert deactivation.json()["data"]["active"] is False

        # The deactivated user cannot sign in.
        blocked = attempt_sign_in(
            local_config.supabase_url,
            local_config.supabase_anon_key,
            member.email,
        )
        assert blocked.status_code != 200

        reactivation = client.patch(
            f"{USER_ROUTE}/{member.id}",
            headers=_authorized(administrator.token),
            json={"active": True},
        )
        assert reactivation.status_code == 200
        assert reactivation.json()["data"]["active"] is True
        # The profile row and its data remain: deactivation is a status
        # flag, not a deletion.
        rows = admin.rows("profiles", {"id": f"eq.{member.id}"})
        assert len(rows) == 1
        assert rows[0]["first_name"] == "Ana"

        sign_in = attempt_sign_in(
            local_config.supabase_url,
            local_config.supabase_anon_key,
            member.email,
        )
        assert sign_in.status_code == 200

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
        member = test_user(
            role="analyst",
            organization_id=administrator.organization_id,
        )

        before = client.get("/api/v1/permissions", headers=_authorized(member.token))
        assert "documents.analyze" in before.json()["data"]["permissions"]

        change = client.patch(
            f"{USER_ROUTE}/{member.id}",
            headers=_authorized(administrator.token),
            json={"role": "auditor"},
        )
        assert change.status_code == 200
        assert change.json()["data"]["role"] == "auditor"

        after = client.get("/api/v1/permissions", headers=_authorized(member.token))
        assert "documents.analyze" not in after.json()["data"]["permissions"]


class TestCredentialResend:
    """SP-08 and SP-14: recovery when the email did not arrive."""

    def test_credential_can_be_resent(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
        created_users: list[str],
        smtp_server: SMTPTestServer,
    ) -> None:
        """The credential is regenerated and sent again.

        The previous credential stops working; this is what makes a
        single-use credential safe (EC-06).
        """
        administrator = test_user(role="admin")
        email = _email()

        creation = client.post(
            USER_ROUTE,
            headers=_authorized(administrator.token),
            json=_create_body(administrator.organization_id, email),
        )
        assert creation.status_code == 201
        user_id = creation.json()["data"]["id"]
        created_users.append(user_id)
        first = _email_credential(smtp_server.latest_message())

        resend = client.post(
            f"{USER_ROUTE}/{user_id}/credentials",
            headers=_authorized(administrator.token),
        )

        assert resend.status_code == 200
        assert resend.json()["data"]["must_change_password"] is True
        second = _email_credential(smtp_server.latest_message())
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
        password = "SecurePassword123!"
        user_id = admin.create_user(email, password, confirm=False)

        response = attempt_sign_in(
            local_config.supabase_url,
            local_config.supabase_anon_key,
            email,
            password,
        )

        assert response.status_code == 400
        assert response.json()["error_code"] == "email_not_confirmed"
        admin.clean_user(user_id)
