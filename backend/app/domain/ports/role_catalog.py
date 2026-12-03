"""Output port for the role catalog and permission matrix.

The domain defines this port and the infrastructure implements it
(`adapters/supabase`). The catalog is **reference data**: its matrix is stored
in `role_permissions`, and adding a permission is an `insert`, not a deployment
(CA-01, CA-13).

Writes are **atomic operations**: the role and its matrix are written together
or not at all. Therefore, the port declares one operation per method, not one
per row.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from app.domain.entities.role import Role


class RoleCatalogRepository(Protocol):
    """Read and write the role catalog."""

    async def list(self) -> Sequence[Role]:
        """All catalog roles and their permissions."""
        ...

    async def get(self, key: str) -> Role | None:
        """The role with this key, or `None` if it does not exist.

        `None` also covers a role that exists but is hidden by RLS: callers
        cannot distinguish the cases, and the response is 404.
        """
        ...

    async def create(self, role: Role) -> None:
        """Create the role and its permission matrix in one operation.

        Raise the corresponding domain error if the key already exists (409)
        or if the matrix references a nonexistent permission (400).
        """
        ...

    async def update(self, role: Role) -> None:
        """Replace the role and its permission matrix in one operation.

        `role.permissions` is the role's **complete** permission set: this
        operation replaces the matrix rather than merging it.
        """
        ...

    async def delete(self, key: str) -> None:
        """Delete the role and its permission matrix."""
        ...
