"""Supabase user administration adapter.

**This is the only place in the backend where the service key appears**
(`SKILL.md` 9.2, CA-08 in HU-03). The same applies to
`scripts/bootstrap_admin.py`, its command-line equivalent.

The exception is **narrow and bounded**:

- It only calls the Supabase Auth administration API to create accounts,
  set credentials, and ban or unban users. It **never** reads or writes
  business data.
- Business data (`profiles`, `organization_members`) is written with the
  **actor's JWT**, so RLS filters the request and the policy authorizes it
  (`SKILL.md` 5.2).
- No end-user request router can reach it without the `usuarios.gestionar`
  permission, and every operation is recorded in the audit log.

**Why use the administration API instead of inserting into `auth.users`.**
Supabase expects coordinated rows in `auth.users` and `auth.identities`, using
GoTrue's internal format, which can change between versions. The administration
API is the supported path. `scripts/bootstrap_admin.py` uses the same approach.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import httpx

from app.config import Config
from app.domain.errors import DuplicateEmailError, UnexpectedError

# Supabase Auth administration API.
USERS_ROUTE = "auth/v1/admin/users"
LINKS_ROUTE = "auth/v1/admin/generate_link"

# The code returned by the administration API when an email is already
# registered. This is the only response value mapped to a domain error.
EMAIL_EXISTS_CODE = "email_exists"

# The duration of an account ban. GoTrue has no "deactivated" state: the ban
# prevents sign-in, while `profiles.active` removes permissions from an
# already-open session.
BAN_DURATION = "876000h"

# The value that lifts the ban.
NO_BAN = "none"


class SupabaseUserAdministrator:
    """Provision accounts in Supabase Auth; provisioning operations only."""

    def __init__(self, http: httpx.AsyncClient, config: Config) -> None:
        """Receive the process HTTP client and project configuration.

        The service key is read **here**, not in the dependency container:
        this is the only module that names it, so it can be checked as
        rigorously as the rest of the code (CA-08).
        """
        self._http = http
        self._url = config.supabase_url.rstrip("/")
        self._service_key = config.supabase_service_role_key

    async def create_account(self, email: str, temporary_password: str) -> UUID:
        """Create the account with its one-time credential.

        The account is **confirmed** so the credential sent by email can be
        used to sign in. If the account is unconfirmed, Supabase responds
        "Email not confirmed" and the emailed credential is unusable
        (HU-03 assumption 4).
        """
        response = await self._http.post(
            f"{self._url}/{USERS_ROUTE}",
            headers=self._headers(),
            json={
                "email": email,
                "password": temporary_password,
                "email_confirm": True,
            },
        )
        if response.status_code == 422 and _error_code(response) == EMAIL_EXISTS_CODE:
            raise DuplicateEmailError()
        if response.status_code not in (200, 201):
            raise UnexpectedError(
                detail=f"Could not create account: {response.status_code}",
            )
        return UUID(str(response.json()["id"]))

    async def account_exists(self, user_id: UUID) -> bool:
        """Check whether the account exists in the identity provider."""
        response = await self._http.get(
            f"{self._url}/{USERS_ROUTE}/{user_id}",
            headers=self._headers(),
        )
        if response.status_code == 200:
            return True
        if response.status_code == 404:
            return False
        raise UnexpectedError(
            detail=f"Could not retrieve account: {response.status_code}",
        )

    async def generate_confirmation_link(self, email: str) -> str:
        """Return the link the user uses to confirm their credential.

        This is a *recovery* link: the user confirms the credential rather
        than creating an account. Signup or magic-link flows authenticate the
        user in one step, making the temporary credential unnecessary
        (HU-03 assumption 4).
        """
        response = await self._http.post(
            f"{self._url}/{LINKS_ROUTE}",
            headers=self._headers(),
            json={"type": "recovery", "email": email},
        )
        if response.status_code != 200:
            raise UnexpectedError(
                detail=f"Could not generate confirmation link: {response.status_code}",
            )
        link = response.json().get("action_link")
        if not isinstance(link, str) or not link:
            raise UnexpectedError(detail="The confirmation link was empty")
        return link

    async def set_password(self, user_id: UUID, password: str) -> None:
        """Replace the account credential."""
        response = await self._http.put(
            f"{self._url}/{USERS_ROUTE}/{user_id}",
            headers=self._headers(),
            json={"password": password, "email_confirm": True},
        )
        if response.status_code not in (200, 204):
            raise UnexpectedError(
                detail=f"Could not set account credential: {response.status_code}",
            )

    async def deactivate_account(self, user_id: UUID) -> None:
        """Prevent the account from signing in."""
        await self._set_ban(user_id, BAN_DURATION)

    async def reactivate_account(self, user_id: UUID) -> None:
        """Restore the account to a state in which it can sign in."""
        await self._set_ban(user_id, NO_BAN)

    async def delete_account(self, user_id: UUID) -> None:
        """Delete the account. Only used to compensate for an incomplete signup."""
        response = await self._http.delete(
            f"{self._url}/{USERS_ROUTE}/{user_id}",
            headers=self._headers(),
        )
        if response.status_code not in (200, 204, 404):
            raise UnexpectedError(
                detail=f"Could not delete account: {response.status_code}",
            )

    async def _set_ban(self, user_id: UUID, duration: str) -> None:
        response = await self._http.put(
            f"{self._url}/{USERS_ROUTE}/{user_id}",
            headers=self._headers(),
            json={"ban_duration": duration},
        )
        if response.status_code not in (200, 204):
            raise UnexpectedError(
                detail=f"Could not update account ban status: {response.status_code}",
            )

    def _headers(self) -> dict[str, str]:
        """Build request headers; the service key is kept here.

        The request goes **to the Auth domain**, not `rest/v1`; therefore the
        URL is absolute and is not resolved by the data client's `base_url`.
        """
        return {
            "apikey": self._service_key,
            "Authorization": f"Bearer {self._service_key}",
            "Content-Type": "application/json",
        }


def _error_code(response: httpx.Response) -> str:
    """Return the administration API error code, if present."""
    try:
        body: Any = response.json()
    except ValueError:
        return ""
    if not isinstance(body, dict):
        return ""
    return str(body.get("error_code", ""))
