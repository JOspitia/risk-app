"""Domain entity for a user profile.

`perfiles` is the business table containing the user's name, role, and
organization. Supabase Auth manages `auth.users`, which the backend does not
read.

The entity **does not** include internal table columns that the client must not
see (`.eliminado_en`, `.creado_en`): a database row and a domain concept are
not the same thing.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Profile:
    """A user's business data."""

    id: UUID
    first_names: str
    last_name: str
    second_last_name: str | None
    display_name: str | None
    email: str
    role: str
    organization_id: UUID | None
    must_change_password: bool
    active: bool

    @property
    def full_name(self) -> str:
        """Name for the audit log and audit context."""
        if self.display_name:
            return self.display_name
        parts = [self.first_names, self.last_name]
        if self.second_last_name:
            parts.append(self.second_last_name)
        return " ".join(parts)


@dataclass(frozen=True)
class Membership:
    """A user's membership in an organization, with their own role.

    Isolation is resolved **here**, not from `perfiles.organizacion_id`:
    A user can belong to multiple teams, while `perfiles` stores only one
    organization (ADR-33). See the comment in `001_initial_schema.sql`.

    `usuario_id` is included because membership is what **lists** the organization's members.
    organization: without it, a membership row does not identify its user.
    """

    organization_id: UUID
    user_id: UUID
    role: str
