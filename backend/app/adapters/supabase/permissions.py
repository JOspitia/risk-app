"""Supabase output adapter for a user's effective permissions.

The database resolves permissions: `public.my_permissions()` is a
`security definer` function with `set row_security = off` that reads the
`role_permissions` matrix through the user's role in `organization_members`.

**The role always comes from membership**, never from the request body or a
header (CA-06). The adapter makes no decisions; it maps the response.

The function returns an **empty** set in the three cases where the user cannot
act: deactivated, not a member of an organization, or assigned a role missing
from the catalog. All three cases return 403.
"""

from __future__ import annotations

from app.adapters.supabase.client import DataClient

# Database RPC that resolves the permission set.
PERMISSIONS_RPC_FUNCTION = "my_permissions"


class PermissionsRepositorySupabase:
    """Implement the permissions port through a database RPC."""

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def effective_permissions(self) -> frozenset[str]:
        """Return the authenticated user's permissions in their active organization."""
        response = await self._cliente.llamar_rpc(PERMISSIONS_RPC_FUNCTION, {})
        if not isinstance(response, list):
            return frozenset()
        return frozenset(str(permission) for permission in response)
