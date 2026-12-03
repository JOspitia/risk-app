"""Tests for isolation and the order in which checks are performed.

The HU-02 mechanism (CA-04, CA-04b, CA-10, CA-11) is tested against
`profiles`, the existing resource with organization-level RLS. Documents,
which the story names, are introduced in HU-06 and HU-09.

The three rules:

1. **Check permission before looking up the row**: if permission is missing,
   return 403 without revealing anything about the resource (CA-04).
2. **A row that is not visible returns 404**: a resource in another
   organization is hidden, and the response does not confirm that its
   identifier exists (CA-04b, CA-11).
3. **Permission controles the action, not ownership**: users can still see
   their own profile without the permission (CA-10).
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser

pytestmark = pytest.mark.integration

PROFILE_ROUTE = "/api/v1/auth/me"
RUTA_MIEMBRO = "/api/v1/users"


def _autorizado(token: str) -> dict[str, str]:
    """Return the headers for an authenticated request."""
    return {"Authorization": f"Bearer {token}"}


class TestCheckOrder:
    """ADR-30: check permission first, then look up the row."""

    def test_member_profile_is_hidden_without_permission(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """CA-04: without `users.manage`, return 403 and no resource data.

        The response reveals neither the person's name nor email; it only says
        that permission is missing.
        """
        analyst = test_user(role="analyst")
        miembro = test_user(role="analyst")

        response = client.get(
            f"{RUTA_MIEMBRO}/{miembro.id}",
            headers=_autorizado(analyst.token),
        )

        assert response.status_code == 403
        assert response.json()["errors"][0]["codigo"] == "forbidden"
        assert response.json()["data"] is None
        assert miembro.email not in response.text

    def test_user_can_still_see_own_profile_without_permission(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """CA-10: permission controles the action, not ownership.

        A user without `users.manage` cannot see other users, but can
        still access their own profile.
        """
        analyst = test_user(role="analyst")

        response = client.get(PROFILE_ROUTE, headers=_autorizado(analyst.token))

        assert response.status_code == 200
        assert response.json()["data"]["id"] == analyst.id


class TestOrganizationIsolation:
    """CA-04b and CA-11: resources in another organization are hidden."""

    def test_profile_from_another_organization_returns_404(
        self,
        client: TestClient,
        test_user: Callable[..., IntegrationUser],
    ) -> None:
        """Return 404 when permission exists but the row is not visible.

        The administrator of organization A has `users.manage`, but the
        profile of a user in organization B is not visible: RLS filters it out
        and the use case returns 404 without confirming that the identifier
        exists.
        """
        administrator = test_user(role="admin")
        other = test_user(role="analyst")
        assert other.organization_id != administrator.organization_id

        response = client.get(
            f"{RUTA_MIEMBRO}/{other.id}",
            headers=_autorizado(administrator.token),
        )

        assert response.status_code == 404
        assert response.json()["errors"][0]["codigo"] == "not_found"
        assert response.json()["data"] is None
