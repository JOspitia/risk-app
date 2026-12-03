"""Tests for effective permission sets and permission checks.

Permissions are checked **in the use case** (`SKILL.md` 9.1), and a failed
check raises `ForbiddenError`: HTTP 403 with the `prohibido` code.

Three rules:

1. **Deny by default**: a permission absent from the set is not granted
   (CA-02). No branch grants access because a permission is absent.
2. A permission **missing from the catalog** is denied just like one that
   exists but is not granted (SP-09).
3. A user **without an organization** has no organization permissions, and the
   error message explains why (SP-02).
"""

from __future__ import annotations

from uuid import UUID

import pytest

from app.application.audit.context import AuditContext
from app.domain.errors import ForbiddenError
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

USUARIO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZACION_ID = UUID("c41a0000-0000-4000-8000-000000000001")


class TestPermissions:
    """Permission set behavior, including missing permissions."""

    def test_missing_permission_is_denied(self) -> None:
        """CA-02 and SP-01: a missing permission raises `ForbiddenError` (403)."""
        permissions = Permissions({"documents.view"})

        # A granted permission passes.
        permissions.require("documents.view")

        # A missing permission is denied.
        with pytest.raises(ForbiddenError) as excepcion:
            permissions.require("users.manage")

        assert excepcion.value.http_status == 403
        assert excepcion.value.code == "forbidden"

    def test_unknown_permission_is_not_granted(self) -> None:
        """SP-09: a permission missing from the catalog is denied.

        Absence never grants access: it does not matter whether the key is
        absent from the catalog or present but missing from the matrix.
        """
        permissions = Permissions({"documents.view"})

        with pytest.raises(ForbiddenError):
            permissions.require("invented.permission")

        assert permissions.allows("invented.permission") is False


class TestAuditContext:
    """Permission checks through the request context."""

    def test_missing_organization_is_explained_in_error(self) -> None:
        """SP-02: without an organization, return 403 with the reason.

        "Missing permission" would not explain the problem: the user does not
        belong to an organization.
        """
        context = AuditContext(user_id=USUARIO_ID, permissions=Permissions({"documents.view"}))

        with pytest.raises(ForbiddenError) as excepcion:
            context.require("documents.view")

        assert excepcion.value.http_status == 403
        assert "organization" in str(excepcion.value)
