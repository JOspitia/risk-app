"""Effective user permissions: a set of grants, not a yes/no flag.

The permission matrix lives in data (`role_permissions`). This service makes no
decisions: it only checks whether a key belongs to the resolved set, and
**denies by default**: a permission absent from the set is not granted.

Checks raise `ForbiddenError`, a domain error with its own HTTP semantics (403).
The check order is fixed (ADR-30): permissions are checked **before** querying
the row, so a 403 response is returned without querying anything.

This module imports nothing from outside the domain; it is the innermost layer
of the core.
"""

from __future__ import annotations

from collections.abc import Iterable

from app.domain.errors import ForbiddenError


class Permissions:
    """The set of effective permissions for a user in their organization.

    This set is immutable and resolved **once per request**. Permissions are
    additive (HU-02 assumption 5): grants from multiple roles accumulate.
    Permissions are never subtracted.
    """

    __slots__ = ("_granted",)

    def __init__(self, granted: Iterable[str] = ()) -> None:
        self._granted: frozenset[str] = frozenset(granted)

    @classmethod
    def empty(cls) -> Permissions:
        """Return an empty set; no permissions are granted.

        This represents a deactivated user, a user without an organization,
        or a user whose role is missing from the catalog. All three return 403.
        """
        return cls()

    @property
    def granted(self) -> frozenset[str]:
        """Return the granted permission keys."""
        return self._granted

    def require(self, permission: str) -> None:
        """Raise `ForbiddenError` if the permission is not granted.

        **Deny by default**: absence means denial, not conditional permission.
        No branch grants access when a permission is absent (CA-02).
        """
        if permission not in self._granted:
            raise ForbiddenError(f"Missing required permission '{permission}'")

    def require_any(self, *permissions: str) -> None:
        """Raise `ForbiddenError` if **none** of the permissions are granted.

        Use this when either of two distinct roles can perform an operation,
        but neither role has every permission. Reading the role catalog requires
        organization administrators to view the matrix and user administrators
        to assign a role.

        This still denies by default: access is granted by **any** listed
        permission, never by their absence.
        """
        if not any(permission in self._granted for permission in permissions):
            raise ForbiddenError(
                "Missing at least one of these permissions: "
                + ", ".join(f"'{permission}'" for permission in permissions)
            )

    def allows(self, permission: str) -> bool:
        """Return whether the permission is granted."""
        return permission in self._granted

    def __repr__(self) -> str:
        return f"Permissions({sorted(self._granted)!r})"
