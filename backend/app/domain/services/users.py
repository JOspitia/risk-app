"""Normalization rules for user data.

This belongs in the domain because it is a pure rule and does not depend on how
the data arrives: the use case applies it, not the transport layer.
"""

from __future__ import annotations


def normalize_email(email: str) -> str:
    """Return the canonical email form: trimmed and lowercase.

    `Ana@X.com` and `ana@x.com` identify the same person (EC-01 and EC-02 in
    HU-03), so email addresses are always compared and stored consistently.
    """
    return email.strip().lower()


def compose_full_name(
    first_name: str,
    first_surname: str,
    second_surname: str | None,
) -> str:
    """Combine the available parts of a person's full name.

    The order follows the HU-03 example: "Luis Ramirez Osorio".
    """
    parts = [first_name, first_surname]
    if second_surname:
        parts.append(second_surname)
    return " ".join(part for part in parts if part)
