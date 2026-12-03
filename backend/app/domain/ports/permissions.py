"""Output port for a user's effective permissions.

The domain defines this port and infrastructure implements it
(`adapters/supabase`). The domain does not know about Supabase, so the method
deals with permissions rather than tables or SQL functions.

The user's identity is **not an argument**; it is carried by the request
credential. Therefore, the role always comes from `organizaciones_miembros`,
never from the request body or a header (CA-06).
"""

from __future__ import annotations

from typing import Protocol


class PermissionsRepository(Protocol):
    """Read the authenticated user's effective permission set."""

    async def effective_permissions(self) -> frozenset[str]:
        """Return the user's permissions in their active organization.

        Return an **empty** set when the user is deactivated, does not belong
        to an organization, or has a role missing from the catalog. All three
        cases return 403.
        """
        ...
