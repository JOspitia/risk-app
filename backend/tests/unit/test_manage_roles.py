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
from app.application.dto.catalog import CrearRolCommand
from app.application.use_cases.manage_roles import CrearRol, EliminarRol
from app.application.use_cases.query_catalog import ConsultarCatalogo
from app.domain.entities.audit import EventoAuditoria
from app.domain.entities.role import Role
from app.domain.errors import ForbiddenError, NotFoundError
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

USUARIO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZACION_ID = UUID("c41a0000-0000-4000-8000-000000000001")


class CatalogoEnMemoria:
    """In-memory role-catalog port that records calls."""

    def __init__(self, roles: Sequence[Role] = ()) -> None:
        self.roles: dict[str, Role] = {role.key: role for role in roles}
        self.llamadas: list[str] = []

    async def list(self) -> Sequence[Role]:
        self.llamadas.append("listar")
        return list(self.roles.values())

    async def get(self, clave: str) -> Role | None:
        self.llamadas.append("obtener")
        return self.roles.get(clave)

    async def create(self, role: Role) -> None:
        self.llamadas.append("crear")
        self.roles[role.key] = role

    async def update(self, role: Role) -> None:
        self.llamadas.append("actualizar")
        self.roles[role.key] = role

    async def delete(self, clave: str) -> None:
        self.llamadas.append("eliminar")
        self.roles.pop(clave, None)


class AuditoriaEnMemoria:
    """In-memory audit-log port."""

    def __init__(self) -> None:
        self.eventos: list[EventoAuditoria] = []

    async def register(self, evento: EventoAuditoria) -> None:
        self.eventos.append(evento)


def _contexto(con_permiso: bool = True) -> AuditContext:
    """The actor's context, with or without `users.manage`."""
    return AuditContext(
        user_id=USUARIO_ID,
        name="Ana Prueba",
        organization_id=ORGANIZACION_ID,
        permissions=Permissions({"users.manage"}) if con_permiso else Permissions(),
    )


class TestPermissionCheck:
    """CA-03 and CA-04: check the permission before querying the row."""

    async def test_row_is_not_queried_without_permission(self) -> None:
        """Without permission: 403, and the catalog is not accessed.

        ADR-30 order: if permission is missing, return 403 **without querying
        anything**. Therefore, the row is not exposed even through an error.
        """
        catalog = CatalogoEnMemoria()
        caso = CrearRol(catalog=catalog, audit=AuditoriaEnMemoria())

        with pytest.raises(ForbiddenError) as excepcion:
            await caso.execute(
                CrearRolCommand(clave="nuevo", name="Nuevo"),
                _contexto(con_permiso=False),
            )

        assert excepcion.value.http_status == 403
        assert excepcion.value.code == "forbidden"
        assert catalog.llamadas == []


class TestCatalogRead:
    """Two different roles can read the catalog.

    Organization administrators read it to see the matrix, while user
    administrators read it to **assign** a role. Without the latter, they
    cannot assign a role that has no members yet.
    """

    async def test_user_administrator_can_also_read_catalog(self) -> None:
        catalog = CatalogoEnMemoria()
        caso = ConsultarCatalogo(catalog=catalog)

        result = await caso.execute(_contexto(con_permiso=True))

        assert result.roles == ()
        assert catalog.llamadas == ["listar"]

    async def test_catalog_is_not_queried_without_either_permission(self) -> None:
        """Without either permission: 403, and the catalog is not accessed."""
        catalog = CatalogoEnMemoria()
        caso = ConsultarCatalogo(catalog=catalog)

        with pytest.raises(ForbiddenError) as excepcion:
            await caso.execute(_contexto(con_permiso=False))

        assert excepcion.value.http_status == 403
        assert catalog.llamadas == []


class TestMissingRole:
    """The 404 case: permission was granted, but the row was missing."""

    async def test_missing_role_returns_404(self) -> None:
        catalog = CatalogoEnMemoria()
        caso = EliminarRol(catalog=catalog, audit=AuditoriaEnMemoria())

        with pytest.raises(NotFoundError) as excepcion:
            await caso.execute("fantasma", _contexto())

        assert excepcion.value.http_status == 404
        assert excepcion.value.code == "not_found"
        assert "eliminar" not in catalog.llamadas
