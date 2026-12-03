"""Generate a temporary password for a new account.

This belongs in the domain because it is a pure rule: a one-time password is
generated with a **cryptographic generator**, never with `random`.

This is a security requirement, not a style choice: a predictable password for
a newly created user is an open door. The password is changed at first sign-in
(`profiles.must_change_password`), which is the **second** safeguard, not the
only one.
"""

from __future__ import annotations

import secrets

# Length of a one-time password.
TEMPORARY_PASSWORD_LENGTH = 20

# Exclude ambiguous characters: a password dictated over the phone must not
# contain `0`/`O` or `1`/`l`.
ALPHABET = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_temporary_password(length: int = TEMPORARY_PASSWORD_LENGTH) -> str:
    """Generate a one-time password for creating a user account.

    Use `secrets`, not `random`: a predictable password is not a password.
    """
    return "".join(secrets.choice(ALPHABET) for _ in range(length))
