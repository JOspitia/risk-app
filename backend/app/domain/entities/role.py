"""Domain entity for a role and its permission matrix.

A role is persisted with its permission assignments. The entity carries the
permissions **granted** to the role because the
administration screen displays them together: the catalog is read in full, not
one role at a time.

`is_system` marks roles provided by the system: they cannot be deleted or have
their permissions modified through the application (CA-09). Changes are made
through a migration, not a click.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Role:
    """A catalog role and the permissions granted to it."""

    key: str
    name: str
    description: str | None
    is_system: bool
    permissions: tuple[str, ...] = ()
