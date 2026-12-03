"""Create the system's first administrator.

The first `admin` is **not created with SQL**. Inserting a user into `auth.users` is
fragile: Supabase expects coordinated rows in `auth.users` and `auth.identities`,
using GoTrue's internal format, which changes between versions. This script uses
Supabase's **admin API**, the supported path, then registers the profile and membership.

It is **idempotent**: if the email already exists, it updates the profile instead of
creating a duplicate. Run it once, after `supabase db push` and before using the app.

This is the only place in the project that uses `service_role` to create users from
the command line. This is justified because no `admin` can yet do so through the UI.
See section 5.6 of `docs/ARCHITECTURE.md`.

Usage:

    uv run python -m scripts.bootstrap_admin \\
        --email admin@example.com \\
        --organization "Initial Team" \\
        --password "a-strong-password"
"""

from __future__ import annotations

import argparse
import secrets
import sys
from dataclasses import dataclass

import httpx

from app.config import get_config

# Length of the generated password. This is a bootstrap value, not a security
# parameter: the password is changed at first sign-in
# (`profiles.must_change_password`).
PASSWORD_LENGTH = 20

# Exclude ambiguous characters: a password dictated over the phone must not
# contain `0`/`O` or `1`/`l`.
ALPHABET = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"

# Pages to scan when searching for a user by email. The Supabase Admin API
# does not filter by email, so list users and filter on the client.
USERS_PER_PAGE = 100
MAX_PAGES = 10


class BootstrapError(Exception):
    """Bootstrap failure shown to the user without a traceback."""


@dataclass(frozen=True)
class BootstrapResult:
    """Actions performed by the script, printed to the console at the end."""

    email: str
    organization: str
    user_id: str
    created: bool
    password: str | None


def generate_password() -> str:
    """Generate a cryptographically strong temporary password.

    Use `secrets`, not `random`: a predictable value is not a password. Requiring
    a password change at first sign-in is the second safeguard, not the only one.
    """
    return "".join(secrets.choice(ALPHABET) for _ in range(PASSWORD_LENGTH))


def _prompt_for_password() -> str:
    """Prompt for the password without echoing it to the console.

    `getpass` does not write the password to the terminal. This is preferable to a
    command-line argument, which remains in shell history and the system process list.
    """
    import getpass

    return getpass.getpass("Administrator password: ")


def _find_user_by_email(
    client: httpx.Client,
    endpoint: str,
    service_role_key: str,
    email: str,
) -> str | None:
    """Find the user's ID by email, or return `None` if no user exists.

    The Supabase admin API does **not** filter by `filter=email.eq.`: it returns
    `{"users": []}` even when the user exists. Verified against the local stack on
    2026-11-28. It does support pagination, so pages are listed until the email is found.

    Pagination has an intentional upper bound: a project with thousands of users should
    not make bootstrap scan every page, and the user should be near the top when creating
    the first administrator.
    """
    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
    }

    page = 1
    while page <= MAX_PAGES:
        response = client.get(
            endpoint,
            params={"page": page, "per_page": USERS_PER_PAGE},
            headers=headers,
        )
        if response.status_code != 200:
            raise BootstrapError(
                f"Could not query the user: {response.status_code} {response.text}"
            )

        body = response.json()
        users = body.get("users") or []
        for user in users:
            if (user.get("email") or "").lower() == email.lower():
                return str(user["id"])

        if len(users) < USERS_PER_PAGE:
            # Last page: no more users.
            return None

        page += 1

    raise BootstrapError(
        f"User '{email}' was not found in the first {MAX_PAGES} pages. "
        "The project has too many users; verify the email or use the Supabase dashboard."
    )


def _create_or_update_user(
    client: httpx.Client,
    base_url: str,
    service_role_key: str,
    email: str,
    password: str,
) -> tuple[str, bool]:
    """Create the user in Supabase Auth, or update it if it already exists.

    Return the user's `id` and whether the user was just created.
    """
    endpoint = f"{base_url}/auth/v1/admin/users"

    user_id = _find_user_by_email(client, endpoint, service_role_key, email)
    if user_id is not None:
        # Update the password so the administrator can sign in with the
        # password just provided.
        response = client.put(
            f"{endpoint}/{user_id}",
            headers={
                "apikey": service_role_key,
                "Authorization": f"Bearer {service_role_key}",
            },
            json={"password": password, "email_confirm": True},
        )
        if response.status_code not in (200, 204):
            raise BootstrapError(
                f"Could not update the user: {response.status_code} {response.text}"
            )
        return user_id, False

    response = client.post(
        endpoint,
        headers={
            "apikey": service_role_key,
            "Authorization": f"Bearer {service_role_key}",
        },
        json={
            "email": email,
            "password": password,
            "email_confirm": True,
        },
    )
    if response.status_code not in (200, 201):
        raise BootstrapError(
            f"Could not create the user: {response.status_code} {response.text}"
        )

    return response.json()["id"], True


def _upsert_profile(
    client: httpx.Client,
    base_url: str,
    service_role_key: str,
    user_id: str,
    email: str,
    first_name: str,
    last_name: str,
    second_last_name: str | None,
    role: str = "admin",
    active: bool = True,
    must_change_password: bool = True,
    organization_id: str | None = None,
) -> None:
    """Register the user's profile.

    This uses the `service_role` API to write to `profiles`. PostgREST merges rows
    conflicting on the primary key, so reruns update the existing profile in place.

    `role` and `active` have defaults so first-admin bootstrap behavior stays unchanged;
    the test-user seeder sets them explicitly.
    """
    url = f"{base_url}/rest/v1/profiles"
    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }

    body = {
        "id": user_id,
        "organization_id": organization_id,
        "role": role,
        "first_name": first_name,
        "last_name": last_name,
        "second_last_name": second_last_name,
        "display_name": f"{first_name} {last_name}".strip(),
        "email": email,
        "must_change_password": must_change_password,
        "active": active,
    }

    response = client.post(
        url,
        params={"on_conflict": "id"},
        headers={**headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
        json=body,
    )
    if response.status_code in (200, 201, 204):
        return

    raise BootstrapError(
        f"Could not register the profile: {response.status_code} {response.text}"
    )


def _upsert_organization(
    client: httpx.Client,
    base_url: str,
    service_role_key: str,
    name: str,
) -> str:
    """Create the organization, or reuse it if one already has that name."""
    url = f"{base_url}/rest/v1/organizations"
    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
        "Content-Type": "application/json",
    }

    response = client.get(
        url,
        params={"name": f"eq.{name}", "select": "id"},
        headers=headers,
    )
    if response.status_code != 200:
        raise BootstrapError(
            f"Could not query the organization: {response.status_code} {response.text}"
        )

    existing = response.json()
    if existing:
        return str(existing[0]["id"])

    response = client.post(
        url,
        headers={**headers, "Prefer": "return=representation"},
        json={"name": name},
    )
    if response.status_code not in (200, 201):
        raise BootstrapError(
            f"Could not create the organization: {response.status_code} {response.text}"
        )

    return str(response.json()[0]["id"])


def _upsert_membership(
    client: httpx.Client,
    base_url: str,
    service_role_key: str,
    organization_id: str,
    user_id: str,
    role: str = "admin",
) -> None:
    """Register the user as a member of the organization with the specified role.

    Without this row, there is no membership for isolation to resolve and the user
    cannot see anything: `organization_members` is the source of isolation (ADR-33).

    The role has a default to preserve first-admin bootstrap behavior; the test-user
    seeder sets it explicitly.
    """
    url = f"{base_url}/rest/v1/organization_members"
    headers = {
        "apikey": service_role_key,
        "Authorization": f"Bearer {service_role_key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }

    response = client.post(
        url,
        headers=headers,
        json={
            "organization_id": organization_id,
            "user_id": user_id,
            "role": role,
        },
    )
    if response.status_code not in (200, 201, 204):
        raise BootstrapError(
            f"Could not register organization membership: {response.status_code} {response.text}"
        )


def run(
    email: str,
    organization: str,
    password: str,
    first_name: str,
    last_name: str,
    second_last_name: str | None,
) -> BootstrapResult:
    """Run the complete bootstrap process."""
    config = get_config()
    base_url = config.supabase_url.rstrip("/")
    service_role_key = config.supabase_service_role_key

    with httpx.Client(timeout=30.0) as client:
        user_id, created = _create_or_update_user(
            client, base_url, service_role_key, email, password
        )
        organization_id = _upsert_organization(client, base_url, service_role_key, organization)
        _upsert_profile(
            client,
            base_url,
            service_role_key,
            user_id,
            email,
            first_name,
            last_name,
            second_last_name,
            role="admin",
            organization_id=organization_id,
        )
        _upsert_membership(client, base_url, service_role_key, organization_id, user_id)

    return BootstrapResult(
        email=email,
        organization=organization,
        user_id=user_id,
        created=created,
        password=password,
    )


def main() -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(
        description="Create the first Risk-app administrator.",
    )
    parser.add_argument(
        "--email", required=True, help="Administrator email."
    )
    parser.add_argument(
        "--organization",
        required=True,
        help="Name of the initial organization.",
    )
    parser.add_argument(
        "--first-name",
        default="Administrator",
        help="Administrator first name.",
    )
    parser.add_argument(
        "--last-name",
        default="Admin",
        help="Administrator last name.",
    )
    parser.add_argument(
        "--second-last-name",
        default=None,
        help="Administrator second last name (optional).",
    )
    parser.add_argument(
        "--password",
        default=None,
        help=(
            "Administrator password. If omitted, one is generated and printed at the end."
        ),
    )
    arguments = parser.parse_args()

    password = arguments.password or generate_password()
    password_generated = arguments.password is None

    try:
        result = run(
            email=arguments.email,
            organization=arguments.organization,
            password=password,
            first_name=arguments.first_name,
            last_name=arguments.last_name,
            second_last_name=arguments.second_last_name,
        )
    except BootstrapError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        print(f"Unexpected error: {error}", file=sys.stderr)
        return 1

    action = "created" if result.created else "updated"
    print("")
    print(f"Administrator {action}: {result.email}")
    print(f"Organization: {result.organization}")
    print(f"User ID: {result.user_id}")
    print("")
    if password_generated:
        print(f"Temporary password: {result.password}")
        print("The user must change it at first sign-in.")
    print("")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
