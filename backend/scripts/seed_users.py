"""Seed test users for manual validation.

All users are created in the specified organization:

- **One user per role in the matrix** (`admin`, `analyst`, `auditor`): with
  a profile and membership, each with its own role. Use them to verify that each
  role sees only what it is allowed to see.
- **An anonymous user**: can sign in to Supabase Auth but has **no row in
  `profiles`**. This is SP-07: the backend responds with `403` and code
  `profile_not_found`, not 401 or 500.
- **An inactive user**: has a profile, but `active = false`. The backend treats
  the user as having no permissions (`security.is_user_active`).

Users are created through the Supabase **Admin API** (`service_role`), not SQL:
manually inserting into `auth.users` is fragile because Supabase expects
coordinated rows in `auth.users` and `auth.identities`, with an internal format
that changes between versions (`ARCHITECTURE.md` 5.6). For the same reason,
`supabase/seed.sql` does not include users.

It is **idempotent**: it can be run again and leaves users in the same state,
with the specified password.

Usage:

    python -m scripts.seed_users
    python -m scripts.seed_users --organization "Validation Team"
    python -m scripts.seed_users --password "a-strong-password"

If `--password` is omitted, one is generated and printed at the end.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass

import httpx

from app.config import get_config
from scripts.bootstrap_admin import (
    BootstrapError,
    _create_or_update_user,
    _upsert_membership,
    _upsert_organization,
    _upsert_profile,
    generate_password,
)

DEFAULT_ORGANIZATION = "Validation Team"
EMAIL_DOMAIN = "example.test"
ROLE_NAMES = {
    "admin": "Administrator",
    "analyst": "Analyst",
    "auditor": "Auditor",
}
ROLE_EMAIL_ALIASES = {
    "admin": "administrator",
    "analyst": "analyst",
    "auditor": "auditor",
}

# Email for the user without a profile. This is the application's "anonymous"
# user: Supabase authentication succeeds, but the backend does not recognize them.
ANONYMOUS_EMAIL = f"no-profile@{EMAIL_DOMAIN}"
# User with a deactivated account.
INACTIVE_EMAIL = f"inactive@{EMAIL_DOMAIN}"
# User with an account suspended in Supabase Auth.
BLOCKED_EMAIL = f"blocked@{EMAIL_DOMAIN}"


@dataclass(frozen=True)
class SeededUser:
    """A seeded user and the expected sign-in behavior."""

    email: str
    role: str | None
    description: str


def _get_matrix_roles(
    client: httpx.Client,
    base_url: str,
    service_role_key: str,
) -> list[str]:
    """Return the roles defined by the permission matrix.

    Read roles from the database rather than hard-coding them, so newly added
    roles are seeded without changing this script.
    """
    url = f"{base_url}/rest/v1/roles"
    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
    }
    response = client.get(url, headers=headers, params={"select": "key", "order": "key"})
    if response.status_code != 200:
        raise BootstrapError(
            f"Could not read roles: {response.status_code} {response.text}"
        )
    return [str(row["key"]) for row in response.json()]


def _delete_profile(
    client: httpx.Client,
    base_url: str,
    service_role_key: str,
    user_id: str,
) -> None:
    """Remove the user's profile.

    The anonymous user is defined by what they **do not** have. Remove a profile
    left by an earlier run to preserve that state.
    """
    url = f"{base_url}/rest/v1/profiles?id=eq.{user_id}"
    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
    }
    response = client.delete(url, headers=headers)
    if response.status_code not in (200, 204):
        raise BootstrapError(
            f"Could not delete the profile: {response.status_code} {response.text}"
        )


def _ban_user(
    client: httpx.Client,
    base_url: str,
    service_role_key: str,
    user_id: str,
) -> None:
    """Ban the account in Supabase Auth.

    The ban is stored in `auth.users`, not `profiles`; Supabase Auth rejects the
    sign-in. This covers SP-06 and reproduces what the app shows for a suspended
    account.
    """
    url = f"{base_url}/auth/v1/admin/users/{user_id}"
    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
        "Content-Type": "application/json",
    }
    response = client.put(
        url,
        headers=headers,
        json={"ban_duration": "876000h"},
    )
    if response.status_code not in (200, 204):
        raise BootstrapError(
            f"Could not block the account: {response.status_code} {response.text}"
        )


def run(organization: str, password: str) -> list[SeededUser]:
    """Seed the users and return the users created."""
    config = get_config()
    base_url = config.supabase_url.rstrip("/")
    service_role_key = config.supabase_service_role_key

    seeded_users: list[SeededUser] = []

    with httpx.Client(timeout=30.0) as client:
        organization_id = _upsert_organization(client, base_url, service_role_key, organization)

        for role in _get_matrix_roles(client, base_url, service_role_key):
            email = f"{ROLE_EMAIL_ALIASES.get(role, role)}@{EMAIL_DOMAIN}"
            user_id, _ = _create_or_update_user(
                client, base_url, service_role_key, email, password
            )
            _upsert_profile(
                client,
                base_url,
                service_role_key,
                user_id,
                email,
                first_name=ROLE_NAMES.get(role, role.replace("_", " ").title()),
                last_name="Test",
                second_last_name=None,
                role=role,
                active=True,
                must_change_password=False,
                organization_id=organization_id,
            )
            _upsert_membership(
                client,
                base_url,
                service_role_key,
                organization_id,
                user_id,
                role=role,
            )
            seeded_users.append(
                SeededUser(
                    email=email,
                    role=ROLE_NAMES.get(role, role),
                    description=(
                        "Can sign in and access the features granted to the "
                        f"{ROLE_NAMES.get(role, role)} role."
                    ),
                )
            )

        # Anonymous user: can sign in to Auth but has no profile.
        user_id, _ = _create_or_update_user(
            client, base_url, service_role_key, ANONYMOUS_EMAIL, password
        )
        _delete_profile(client, base_url, service_role_key, user_id)
        seeded_users.append(
            SeededUser(
                email=ANONYMOUS_EMAIL,
                role=None,
                description=(
                    "Can sign in, but the API returns 403 because no profile exists (SP-07)."
                ),
            )
        )

        # Inactive user: has a profile, but the account is deactivated.
        user_id, _ = _create_or_update_user(
            client, base_url, service_role_key, INACTIVE_EMAIL, password
        )
        _upsert_profile(
            client,
            base_url,
            service_role_key,
            user_id,
            INACTIVE_EMAIL,
            first_name="Inactive",
            last_name="Test",
            second_last_name=None,
            role="analyst",
            active=False,
            must_change_password=False,
            organization_id=organization_id,
        )
        _upsert_membership(
            client,
            base_url,
            service_role_key,
            organization_id,
            user_id,
            role="analyst",
        )
        seeded_users.append(
            SeededUser(
                email=INACTIVE_EMAIL,
                role="Analyst (inactive)",
                description=(
                    "Can authenticate with Supabase, but the backend denies access "
                    "because the account is inactive."
                ),
            )
        )

        # Blocked user: Supabase Auth suspends the account, so sign-in is rejected
        # before the backend sees the token.
        user_id, _ = _create_or_update_user(
            client, base_url, service_role_key, BLOCKED_EMAIL, password
        )
        _upsert_profile(
            client,
            base_url,
            service_role_key,
            user_id,
            BLOCKED_EMAIL,
            first_name="Blocked",
            last_name="Test",
            second_last_name=None,
            role="analyst",
            active=True,
            must_change_password=False,
            organization_id=organization_id,
        )
        _upsert_membership(
            client,
            base_url,
            service_role_key,
            organization_id,
            user_id,
            role="analyst",
        )
        _ban_user(client, base_url, service_role_key, user_id)
        seeded_users.append(
            SeededUser(
                email=BLOCKED_EMAIL,
                role="Analyst (blocked)",
                description=(
                    "The account is suspended in Supabase Auth, so sign-in is "
                    "rejected before reaching the API (SP-06)."
                ),
            )
        )

    return seeded_users


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed test users.")
    parser.add_argument(
        "--organization",
        dest="organization",
        default=DEFAULT_ORGANIZATION,
        help="Organization that will contain the test users.",
    )
    parser.add_argument(
        "--password",
        dest="password",
        default=None,
        help="Password for all users. A random one is generated when omitted.",
    )
    arguments = parser.parse_args()

    password = arguments.password or generate_password()
    try:
        seeded_users = run(arguments.organization, password)
    except BootstrapError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print()
    print("Test users")
    print("===================")
    print()
    for user in seeded_users:
        print(f"  {user.email}")
        print(f"      role: {user.role or 'no profile'}")
        print(f"      {user.description}")
        print()
    print(f"  password (all users): {password}")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
