"""Output port for account provisioning.

The domain defines this port and the infrastructure implements it
(`adapters/supabase/admin.py`). It is the **narrow, bounded** exception
described in `SKILL.md` 9.2: the service key is used only to provision
accounts in Supabase Auth, never to read or write business data.

The port describes **accounts**, not tables or tokens: the implementation
decides how an account is created; the use case decides when.
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID


class UserAdministrator(Protocol):
    """Provisioning accounts with the identity provider."""

    async def create_account(self, email: str, temporary_password: str) -> UUID:
        """Create the account with a one-time credential.

        The account is **confirmed** so the emailed credential can be used to
        sign in. Supabase responds "Email not confirmed" for an unconfirmed
        account (HU-03 assumption 4).

        Raises `DuplicateEmailError` if the email is already in use.
        """
        ...

    async def account_exists(self, user_id: UUID) -> bool:
        """Whether the account exists with the identity provider.

        The use case uses this to distinguish "does not exist" from "belongs
        to another organization": RLS enforces business-data isolation by
        hiding the row, but the response must distinguish these cases
        (HU-03 SP-11).
        """
        ...

    async def generate_confirmation_link(self, email: str) -> str:
        """The link the user uses to confirm their password.

        This is a *recovery* link: the user **confirms the credential** rather
        than signing up. Signup or magic-link flows authenticate the user in
        one step, making the temporary credential unnecessary
        (HU-03 assumption 4).
        """
        ...

    async def set_password(self, user_id: UUID, password: str) -> None:
        """Replace the account credential.

        This is used when resending a credential: the previous one stops working.
        """
        ...

    async def deactivate_account(self, user_id: UUID) -> None:
        """Prevent the account from signing in."""
        ...

    async def reactivate_account(self, user_id: UUID) -> None:
        """Return the account to a state in which it can sign in."""
        ...

    async def delete_account(self, user_id: UUID) -> None:
        """Delete the account.

        Only used to compensate for an incomplete signup: the account was
        created but its profile was not, and an account without a profile
        cannot do anything (HU-01 SP-07).
        """
        ...
