"""Tests for closing the privilege-escalation path in `profiles`.

The `profiles_update` policy (migration 002) did not inspect the
columns: its `with check` only checked which row was being updated. An
authenticated user could `UPDATE` their own row and manually change `role`,
`active`, or `organization_id`. Migration 014 closes this path with a
`BEFORE UPDATE` trigger that compares the old and new rows.

These tests run against local Supabase: a repository mock would not detect a
policy error, which is exactly what they are testing.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.config import Config

from .conftest import IntegrationUser, SupabaseAdmin, update_profile

pytestmark = pytest.mark.integration


@pytest.fixture
def regular_user(test_user: Any) -> IntegrationUser:
    """A team user without the `users.manage` permission."""
    return test_user(role="analyst")


@pytest.fixture
def administrator(test_user: Any) -> IntegrationUser:
    """A user with `users.manage`, who can administer users (HU-03)."""
    return test_user(role="admin")


def _update(
    local_config: Config,
    token: str,
    user_id: str,
    changes: dict[str, Any],
) -> Any:
    return update_profile(
        local_config.supabase_url,
        local_config.supabase_anon_key,
        token,
        user_id,
        changes,
    )


class TestPrivilegeEscalation:
    """A regular user cannot change the attributes that grant privileges."""

    def test_user_cannot_change_own_role(
        self,
        local_config: Config,
        regular_user: IntegrationUser,
    ) -> None:
        """Under the old policy, a user could make themselves an `admin`."""
        response = _update(
            local_config,
            regular_user.token,
            regular_user.id,
            {"role": "admin"},
        )
        assert response.status_code == 403

    def test_user_cannot_reactivate_self(
        self,
        local_config: Config,
        test_user: Any,
        admin: SupabaseAdmin,
    ) -> None:
        """A deactiveted user cannot reactivete their own account.

        `active` determines whether the user exists for
        `security.is_user_active()`: setting it to `true` would restore
        access without anyone's permission.

        The response is **not** 403, and this is not a trigger defect: a
        deactiveted user cannot read their own row either. The
        `profiles_read` policy requires `es_user_active()` in both
        branches, so the `PATCH` matches no rows and PostgREST responds 204
        with zero affected rows. What matters is that the row remains
        unchanged, which `test_status_remains_unchanged` verifies.
        """
        deactivated_user = test_user(active=False)
        response = _update(
            local_config,
            deactivated_user.token,
            deactivated_user.id,
            {"active": True},
        )
        assert response.status_code in (204, 403)
        rows = admin.rows("profiles", {"id": f"eq.{deactivated_user.id}"})
        assert rows[0]["active"] is False

    def test_user_cannot_change_own_organization(
        self,
        local_config: Config,
        regular_user: IntegrationUser,
    ) -> None:
        response = _update(
            local_config,
            regular_user.token,
            regular_user.id,
            {"organization_id": "00000000-0000-4000-8000-000000000000"},
        )
        assert response.status_code == 403

    def test_role_remains_unchanged(
        self,
        local_config: Config,
        admin: SupabaseAdmin,
        regular_user: IntegrationUser,
    ) -> None:
        """The row stayed unchanged, confirming that the update was rejected."""
        _update(
            local_config,
            regular_user.token,
            regular_user.id,
            {"role": "admin"},
        )
        rows = admin.rows("profiles", {"id": f"eq.{regular_user.id}"})
        assert rows[0]["role"] == "analyst"

    def test_organization_remains_unchanged(
        self,
        local_config: Config,
        admin: SupabaseAdmin,
        regular_user: IntegrationUser,
    ) -> None:
        _update(
            local_config,
            regular_user.token,
            regular_user.id,
            {"organization_id": "00000000-0000-4000-8000-000000000000"},
        )
        rows = admin.rows("profiles", {"id": f"eq.{regular_user.id}"})
        assert str(rows[0]["organization_id"]) == regular_user.organization_id

    def test_status_remains_unchanged(
        self,
        local_config: Config,
        admin: SupabaseAdmin,
        test_user: Any,
    ) -> None:
        deactivated_user = test_user(active=False)
        _update(local_config, deactivated_user.token, deactivated_user.id, {"active": True})
        rows = admin.rows("profiles", {"id": f"eq.{deactivated_user.id}"})
        assert rows[0]["active"] is False


class TestUserAdministration:
    """Users with `users.manage` can make changes, as HU-03 requires."""

    def test_administrator_can_change_role(
        self,
        local_config: Config,
        admin: SupabaseAdmin,
        administrator: IntegrationUser,
        test_user: Any,
    ) -> None:
        """The administrator manages **their own** organization.

        Both users belong to the same team: organization isolation (ADR-33)
        determines whom the administrator can manage, and migration 015 makes
        this explicit in the `profiles` read policy. Before that migration,
        an administrator could view and edit a user's profile in another
        organization.
        """
        regular_user = test_user(
            role="analyst",
            organization_id=administrator.organization_id,
        )
        response = _update(
            local_config,
            administrator.token,
            regular_user.id,
            {"role": "auditor"},
        )
        assert response.status_code in (200, 204)
        rows = admin.rows("profiles", {"id": f"eq.{regular_user.id}"})
        assert rows[0]["role"] == "auditor"

    def test_administrator_can_deactivate_user(
        self,
        local_config: Config,
        admin: SupabaseAdmin,
        administrator: IntegrationUser,
        test_user: Any,
    ) -> None:
        """The administrator deactivetes a member of their own organization."""
        regular_user = test_user(
            role="analyst",
            organization_id=administrator.organization_id,
        )
        response = _update(
            local_config,
            administrator.token,
            regular_user.id,
            {"active": False},
        )
        assert response.status_code in (200, 204)
        rows = admin.rows("profiles", {"id": f"eq.{regular_user.id}"})
        assert rows[0]["active"] is False


class TestAllowedUserActions:
    """The guard protects privilege-granting fields, not personal details."""

    def test_user_can_change_own_name(
        self,
        local_config: Config,
        admin: SupabaseAdmin,
        regular_user: IntegrationUser,
    ) -> None:
        """The policy has always allowed users to edit their own name."""
        response = _update(
            local_config,
            regular_user.token,
            regular_user.id,
            {"first_name": "Ana Maria"},
        )
        assert response.status_code in (200, 204)
        rows = admin.rows("profiles", {"id": f"eq.{regular_user.id}"})
        assert rows[0]["first_name"] == "Ana Maria"
