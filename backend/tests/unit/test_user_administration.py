"""Tests for the user administration use cases.

These tests cover the use case **rules**, not SQL:

1. The permission is checked **in the use case** and **before** any query:
   without `users.manage`, the response is 403 and nothing is created
   (CA-06, SP-01).
2. A role missing from the matrix returns 422 and **the user is not created**
   (SP-06).
3. If the email provider fails, the account **remains created** and the response
   reports the failure (SP-08, CA-14).
4. A deactivated user cannot be edited without reactivation (SP-12), an
   administrator cannot revoke their own permissions (SP-10), and the
   organization cannot be left without an active administrator (SP-09).
5. A user from **another** organization receives 403, not 404: the account
   exists, but does not belong to this team (SP-11, CA-09).

The **full name** and **canonical email** rules live in the domain; actual SQL
is tested against local Supabase in `tests/integration/test_user_administration.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.application.audit.context import AuditContext
from app.application.dto.user import (
    CreateUserCommand,
    UpdateUserCommand,
)
from app.application.use_cases.create_user import CreateUser
from app.application.use_cases.update_user import UpdateUser
from app.domain.entities.audit import AuditEvent
from app.domain.entities.profile import Membership, Profile
from app.domain.entities.role import Role
from app.domain.errors import (
    DeactivatedUserError,
    ForbiddenError,
    LastAdministratorError,
    NotificationFailedError,
    OwnRoleChangeError,
    UnknownRoleError,
)
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

ADMIN_USER_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ANALYST_USER_ID = UUID("5c1b2a30-11bb-4c44-9a11-0f1e2d3c4b5a")
EXTERNAL_USER_ID = UUID("7e2c3b41-22cc-4d55-8b22-1a2b3c4d5e6f")
ORGANIZATION_ID = UUID("c41a0000-0000-4000-8000-000000000001")

ADMIN_PERMISSIONS = ("users.manage", "documents.view", "documents.analyze")
ANALYST_PERMISSIONS = ("documents.view", "documents.analyze")

CATALOG = (
    Role(
        key="admin",
        name="Administrator",
        description=None,
        is_system=True,
        permissions=ADMIN_PERMISSIONS,
    ),
    Role(
        key="analyst",
        name="Analyst",
        description=None,
        is_system=True,
        permissions=ANALYST_PERMISSIONS,
    ),
)


def _profile(
    user_id: UUID = ANALYST_USER_ID,
    role: str = "analyst",
    active: bool = True,
) -> Profile:
    return Profile(
        id=user_id,
        first_names="Ana",
        last_name="Test",
        second_last_name=None,
        display_name="Ana Restrepo",
        email=f"{user_id.hex[:6]}@example.co",
        role=role,
        organization_id=ORGANIZATION_ID,
        must_change_password=False,
        active=active,
    )


class InMemoryProfiles:
    """In-memory profile port."""

    def __init__(self, profiles: Sequence[Profile] = ()) -> None:
        self.profiles: dict[UUID, Profile] = {profile.id: profile for profile in profiles}

    async def get(self, user_id: UUID) -> Profile | None:
        return self.profiles.get(user_id)

    async def current_membership(self, user_id: UUID) -> Membership | None:
        return None

    async def confirm_password_change(self, user_id: UUID) -> None:
        return None

    async def list(self, user_ids: Sequence[UUID]) -> Sequence[Profile]:
        return [self.profiles[user_id] for user_id in user_ids if user_id in self.profiles]

    async def record(self, profile: Profile) -> None:
        self.profiles[profile.id] = profile

    async def change_role(self, user_id: UUID, role: str) -> None:
        self.profiles[user_id] = replace(self.profiles[user_id], role=role)

    async def change_status(self, user_id: UUID, active: bool) -> None:
        self.profiles[user_id] = replace(self.profiles[user_id], active=active)

    async def mark_must_change_password(self, user_id: UUID) -> None:
        return None


class InMemoryMemberships:
    """In-memory membership port."""

    def __init__(self, memberships: Sequence[Membership] = ()) -> None:
        self.memberships: list[Membership] = list(memberships)

    async def record(self, organization_id: UUID, user_id: UUID, role: str) -> None:
        self.memberships.append(
            Membership(organization_id=organization_id, user_id=user_id, role=role),
        )

    async def change_role(
        self,
        organization_id: UUID,
        user_id: UUID,
        role: str,
    ) -> None:
        for index, membership in enumerate(self.memberships):
            if membership.organization_id == organization_id and membership.user_id == user_id:
                self.memberships[index] = Membership(
                    organization_id=organization_id,
                    user_id=user_id,
                    role=role,
                )

    async def find(
        self,
        organization_id: UUID,
        user_id: UUID,
    ) -> Membership | None:
        for membership in self.memberships:
            if membership.organization_id == organization_id and membership.user_id == user_id:
                return membership
        return None

    async def list(self, organization_id: UUID) -> Sequence[Membership]:
        return [
            membership
            for membership in self.memberships
            if membership.organization_id == organization_id
        ]


class InMemoryCatalog:
    """In-memory role catalog port."""

    def __init__(self, roles: Sequence[Role] = CATALOG) -> None:
        self.roles: dict[str, Role] = {role.key: role for role in roles}

    async def list(self) -> Sequence[Role]:
        return list(self.roles.values())

    async def get(self, key: str) -> Role | None:
        return self.roles.get(key)


class InMemoryUserAdministrator:
    """In-memory provisioning port. Records calls."""

    def __init__(self, existing: Sequence[UUID] = ()) -> None:
        self.calls: list[str] = []
        self.created: list[tuple[str, str]] = []
        self.existing: set[UUID] = set(existing)

    async def create_account(self, email: str, temporary_password: str) -> UUID:
        self.calls.append("create")
        self.created.append((email, temporary_password))
        return ANALYST_USER_ID

    async def account_exists(self, user_id: UUID) -> bool:
        self.calls.append("exists")
        return user_id in self.existing

    async def generate_confirmation_link(self, email: str) -> str:
        self.calls.append("link")
        return f"https://example.co/confirm?email={email}"

    async def set_password(self, user_id: UUID, password: str) -> None:
        self.calls.append("set_password")

    async def deactivate_account(self, user_id: UUID) -> None:
        self.calls.append("deactivate")

    async def reactivate_account(self, user_id: UUID) -> None:
        self.calls.append("reactivate")

    async def delete_account(self, user_id: UUID) -> None:
        self.calls.append("delete")


class InMemoryNotifier:
    """In-memory email port. It can fail like the real provider."""

    def __init__(self, fails: bool = False) -> None:
        self.fails = fails
        self.sent: list[tuple[str, str, str]] = []

    async def send_temporary_credential(
        self,
        email: str,
        temporary_password: str,
        confirmation_link: str,
    ) -> None:
        if self.fails:
            raise RuntimeError("The email provider is unavailable")
        self.sent.append((email, temporary_password, confirmation_link))


class InMemoryAudit:
    """In-memory audit log port."""

    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    async def record(self, event: AuditEvent) -> None:
        self.events.append(event)


def _context(with_permission: bool = True, user_id: UUID = ADMIN_USER_ID) -> AuditContext:
    """The actor's context."""
    return AuditContext(
        user_id=user_id,
        name="Ana Test",
        organization_id=ORGANIZATION_ID,
        permissions=Permissions({"users.manage"}) if with_permission else Permissions(),
    )


def _create_command(role: str = "analyst") -> CreateUserCommand:
    return CreateUserCommand(
        first_names="Luis",
        last_name="Ramirez",
        second_last_name="Osorio",
        email="Luis@Example.co",
        role=role,
        organization_id=ORGANIZATION_ID,
    )


class TestPermission:
    """CA-06 and SP-01: nothing is created without `users.manage`."""

    async def test_user_is_not_created_without_permission(self) -> None:
        administrator = InMemoryUserAdministrator()
        use_case = CreateUser(
            profiles=InMemoryProfiles(),
            memberships=InMemoryMemberships(),
            catalog=InMemoryCatalog(),
            administrator=administrator,
            notifier=InMemoryNotifier(),
            audit=InMemoryAudit(),
        )

        with pytest.raises(ForbiddenError) as exception:
            await use_case.execute(_create_command(), _context(with_permission=False))

        assert exception.value.http_status == 403
        assert exception.value.code == "forbidden"
        assert administrator.calls == []


class TestUnknownRole:
    """SP-06: an unknown role returns 422 and the user is not created."""

    async def test_unknown_role_does_not_create_user(self) -> None:
        administrator = InMemoryUserAdministrator()
        use_case = CreateUser(
            profiles=InMemoryProfiles(),
            memberships=InMemoryMemberships(),
            catalog=InMemoryCatalog(),
            administrator=administrator,
            notifier=InMemoryNotifier(),
            audit=InMemoryAudit(),
        )

        with pytest.raises(UnknownRoleError) as exception:
            await use_case.execute(_create_command(role="superadmin"), _context())

        assert exception.value.http_status == 422
        assert exception.value.code == "unknown_role"
        assert administrator.calls == []


class TestEmailFailure:
    """SP-08 and CA-14: the account remains created and the response reports it."""

    async def test_email_failure_leaves_account_created(self) -> None:
        administrator = InMemoryUserAdministrator()
        audit = InMemoryAudit()
        use_case = CreateUser(
            profiles=InMemoryProfiles(),
            memberships=InMemoryMemberships(),
            catalog=InMemoryCatalog(),
            administrator=administrator,
            notifier=InMemoryNotifier(fails=True),
            audit=audit,
        )

        with pytest.raises(NotificationFailedError) as exception:
            await use_case.execute(_create_command(), _context())

        assert exception.value.http_status == 500
        assert exception.value.code == "notification_failed"
        # The account was created and is **not deleted**: resend the credential.
        assert len(administrator.created) == 1
        assert "delete" not in administrator.calls
        assert "resend" in str(exception.value).lower()
        # The creation is also recorded in the audit log: it happened.
        assert [event.action for event in audit.events] == ["user.created"]


class TestLastAdministrator:
    """SP-09 and CA-10: the organization cannot be left without an administrator."""

    async def test_last_administrator_cannot_be_deactivated(self) -> None:
        profiles = InMemoryProfiles([_profile(ADMIN_USER_ID, role="admin")])
        memberships = InMemoryMemberships(
            [Membership(organization_id=ORGANIZATION_ID, user_id=ADMIN_USER_ID, role="admin")],
        )
        administrator = InMemoryUserAdministrator()
        use_case = UpdateUser(
            profiles=profiles,
            memberships=memberships,
            catalog=InMemoryCatalog(),
            administrator=administrator,
            audit=InMemoryAudit(),
        )

        with pytest.raises(LastAdministratorError) as exception:
            await use_case.execute(
                UpdateUserCommand(user_id=ADMIN_USER_ID, active=False),
                _context(),
            )

        assert exception.value.http_status == 422
        assert exception.value.code == "last_administrator"
        assert "deactivate" not in administrator.calls


class TestSelfRoleChange:
    """SP-10: an administrator cannot revoke their own permissions."""

    async def test_cannot_assign_self_a_role_with_fewer_permissions(self) -> None:
        profiles = InMemoryProfiles([_profile(ADMIN_USER_ID, role="admin")])
        memberships = InMemoryMemberships(
            [Membership(organization_id=ORGANIZATION_ID, user_id=ADMIN_USER_ID, role="admin")],
        )
        use_case = UpdateUser(
            profiles=profiles,
            memberships=memberships,
            catalog=InMemoryCatalog(),
            administrator=InMemoryUserAdministrator(),
            audit=InMemoryAudit(),
        )

        with pytest.raises(OwnRoleChangeError) as exception:
            await use_case.execute(
                UpdateUserCommand(user_id=ADMIN_USER_ID, role="analyst"),
                _context(),
            )

        assert exception.value.http_status == 422
        assert exception.value.code == "self_role_change"


class TestDeactivatedUser:
    """SP-12: a deactivated user cannot be edited without reactivation."""

    async def test_deactivated_users_role_is_not_changed(self) -> None:
        profiles = InMemoryProfiles([_profile(ANALYST_USER_ID, active=False)])
        memberships = InMemoryMemberships(
            [
                Membership(
                    organization_id=ORGANIZATION_ID,
                    user_id=ANALYST_USER_ID,
                    role="analyst",
                ),
            ],
        )
        use_case = UpdateUser(
            profiles=profiles,
            memberships=memberships,
            catalog=InMemoryCatalog(),
            administrator=InMemoryUserAdministrator(),
            audit=InMemoryAudit(),
        )

        with pytest.raises(DeactivatedUserError) as exception:
            await use_case.execute(
                UpdateUserCommand(user_id=ANALYST_USER_ID, role="admin"),
                _context(),
            )

        assert exception.value.http_status == 422
        assert exception.value.code == "user_deactivated"


class TestOrganizationIsolation:
    """SP-11 and CA-09: a user from another organization receives 403."""

    async def test_user_from_another_organization_gets_403(self) -> None:
        administrator = InMemoryUserAdministrator(existing=[EXTERNAL_USER_ID])
        use_case = UpdateUser(
            profiles=InMemoryProfiles(),
            memberships=InMemoryMemberships(),
            catalog=InMemoryCatalog(),
            administrator=administrator,
            audit=InMemoryAudit(),
        )

        with pytest.raises(ForbiddenError) as exception:
            await use_case.execute(
                UpdateUserCommand(user_id=EXTERNAL_USER_ID, role="analyst"),
                _context(),
            )

        assert exception.value.http_status == 403
        assert exception.value.code == "forbidden"


class TestRequestValidation:
    """SP-04 and SP-05: the request is validated before anything is changed."""

    def test_missing_required_field_returns_422(
        self,
        client: TestClient,
        test_token: Any,
    ) -> None:
        response = client.post(
            "/api/v1/users",
            headers={"Authorization": f"Bearer {test_token()}"},
            json={
                "last_name": "Ramirez",
                "email": "luis@example.co",
                "role": "analyst",
                "organization_id": str(ORGANIZATION_ID),
            },
        )

        assert response.status_code == 422
        assert response.json()["errors"][0]["code"] == "request_validation_error"

    def test_invalid_email_format_returns_422(
        self,
        client: TestClient,
        test_token: Any,
    ) -> None:
        response = client.post(
            "/api/v1/users",
            headers={"Authorization": f"Bearer {test_token()}"},
            json={
                "first_name": "Luis",
                "last_name": "Ramirez",
                "email": "this-is-not-an-email",
                "role": "analyst",
                "organization_id": str(ORGANIZATION_ID),
            },
        )

        assert response.status_code == 422
        assert response.json()["errors"][0]["code"] == "request_validation_error"


class TestTemporaryPassword:
    """CA-03: the system generates the password with `secrets`."""

    def test_temporary_password_uses_cryptographic_randomness(self) -> None:
        from app.domain.services import credentials

        first = credentials.generate_temporary_password()
        second = credentials.generate_temporary_password()

        assert len(first) == 20
        assert first != second
        # The generator is cryptographic: `secrets`, not `random`.
        source = Path(credentials.__file__).read_text(encoding="utf-8")
        assert "secrets.choice" in source
        assert "import random" not in source


class TestServiceRole:
    """CA-08: the service-role key stays within the administration adapter."""

    async def test_service_role_only_calls_identity_api(self) -> None:
        import httpx

        from app.adapters.supabase.admin import SupabaseUserAdministrator
        from app.config import Config

        requests: list[httpx.Request] = []

        def handle(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, json={"id": str(ANALYST_USER_ID)})

        config = Config(
            supabase_url="https://example.supabase.co",
            supabase_anon_key="pub",
            supabase_service_role_key="service-key",
        )
        http = httpx.AsyncClient(transport=httpx.MockTransport(handle))
        adapter = SupabaseUserAdministrator(http, config)

        await adapter.create_account("luis@example.co", "TemporaryPassword1")

        assert requests
        for request in requests:
            # The service key does not reach business data: the adapter only
            # communicates with the Auth Admin API.
            assert "/rest/v1/" not in str(request.url)
            assert request.headers["apikey"] == "service-key"

    def test_service_role_is_not_named_in_any_other_module(self) -> None:
        import app

        root = Path(app.__file__).parent
        with_key = {
            path
            for path in root.rglob("*.py")
            if "supabase_service_role_key" in path.read_text(encoding="utf-8")
        }

        # Exactly three locations: where the variable is declared, where it
        # reports whether it is configured (the health probe does not send it) and
        # is sent (the administration adapter).
        assert with_key <= {
            root / "config.py",
            root / "adapters" / "http" / "health.py",
            root / "adapters" / "supabase" / "admin.py",
        }
