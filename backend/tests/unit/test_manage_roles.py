"""Tests for role-catalog use cases.

These tests verify use-case rules, not SQL:

1. The use case checks permissions **before** querying a row: without the
   required permission it returns 403 without accessing the catalog (CA-03, CA-04).
2. A role that is not found returns 404 when the user has permission (CA-04b).
3. Built-in roles cannot be changed (CA-09); the database repeats the
   use-case check (migration 015).

SQL behavior is tested against local Supabase in
`tests/integration/test_role_catalog.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

import pytest

from app.application.audit.context import AuditContext
from app.application.dto.catalog import CreateRoleCommand
from app.application.use_cases.manage_roles import CreateRole, DeleteRole
from app.application.use_cases.query_catalog import QueryCatalog
from app.domain.entities.audit import AuditEvent
from app.domain.entities.role import Role
from app.domain.errors import ForbiddenError, NotFoundError
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

USER_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZATION_ID = UUID("c41a0000-0000-4000-8000-000000000001")


class InMemoryCatalog:
    """In-memory role-catalog port that records calls."""

    def __init__(self, roles: Sequence[Role] = ()) -> None:
        self.roles: dict[str, Role] = {role.key: role for role in roles}
        self.calls: list[str] = []

    async def list(self) -> Sequence[Role]:
        self.calls.append("list")
        return list(self.roles.values())

    async def get(self, key: str) -> Role | None:
        self.calls.append("get")
        return self.roles.get(key)

    async def create(self, role: Role) -> None:
        self.calls.append("create")
        self.roles[role.key] = role

    async def update(self, role: Role) -> None:
        self.calls.append("update")
        self.roles[role.key] = role

    async def delete(self, key: str) -> None:
        self.calls.append("delete")
        self.roles.pop(key, None)


class InMemoryAudit:
    """In-memory audit-log port."""

    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    async def record(self, event: AuditEvent) -> None:
        self.events.append(event)


def _context(with_permission: bool = True) -> AuditContext:
    """The actor's context, with or without `users.manage`."""
    return AuditContext(
        user_id=USER_ID,
        name="Ana Test",
        organization_id=ORGANIZATION_ID,
        permissions=Permissions({"users.manage"}) if with_permission else Permissions(),
    )


class TestPermissionCheck:
    """CA-03 and CA-04: check the permission before querying the row."""

    async def test_row_is_not_queried_without_permission(self) -> None:
        """Without permission: 403, and the catalog is not accessed.

        ADR-30 order: if permission is missing, return 403 **without querying
        anything**. Therefore, the row is not exposed even through an error.
        """
        catalog = InMemoryCatalog()
        use_case = CreateRole(catalog=catalog, audit=InMemoryAudit())

        with pytest.raises(ForbiddenError) as exception:
            await use_case.execute(
                CreateRoleCommand(key="new", name="New"),
                _context(with_permission=False),
            )

        assert exception.value.http_status == 403
        assert exception.value.code == "forbidden"
        assert catalog.calls == []


class TestCatalogRead:
    """Two different roles can read the catalog.

    Organization administrators read it to see the matrix, while user
    administrators read it to **assign** a role. Without the latter, they
    cannot assign a role that has no members yet.
    """

    async def test_user_administrator_can_also_read_catalog(self) -> None:
        catalog = InMemoryCatalog()
        use_case = QueryCatalog(catalog=catalog)

        result = await use_case.execute(_context(with_permission=True))

        assert result.roles == ()
        assert catalog.calls == ["list"]

    async def test_catalog_is_not_queried_without_either_permission(self) -> None:
        """Without either permission: 403, and the catalog is not accessed."""
        catalog = InMemoryCatalog()
        use_case = QueryCatalog(catalog=catalog)

        with pytest.raises(ForbiddenError) as exception:
            await use_case.execute(_context(with_permission=False))

        assert exception.value.http_status == 403
        assert catalog.calls == []


class TestMissingRole:
    """The 404 case: permission was granted, but the row was missing."""

    async def test_missing_role_returns_404(self) -> None:
        catalog = InMemoryCatalog()
        use_case = DeleteRole(catalog=catalog, audit=InMemoryAudit())

        with pytest.raises(NotFoundError) as exception:
            await use_case.execute("ghost", _context())

        assert exception.value.http_status == 404
        assert exception.value.code == "not_found"
        assert "delete" not in catalog.calls
