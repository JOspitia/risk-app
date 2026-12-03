"""Document deletion respects permissions and the storage-before-database order (HU-12)."""

from __future__ import annotations

from uuid import UUID

import pytest

from app.application.audit.context import AuditContext
from app.application.use_cases.documents import EliminarDocumento
from app.domain.entities.audit import EventoAuditoria
from app.domain.entities.document import Document
from app.domain.errors import (
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    UnexpectedError,
)
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

DOCUMENTO_ID = UUID("d81a0000-0000-4000-8000-000000000002")
DUENO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
OTRO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf8")
ORG_ID = UUID("c41a0000-0000-4000-8000-000000000001")
RUTA = f"{ORG_ID}/{DUENO_ID}/{DOCUMENTO_ID}.pdf"


def _documento(path: str | None = RUTA) -> Document:
    return Document(
        id=DOCUMENTO_ID,
        user_id=DUENO_ID,
        organization_id=ORG_ID,
        file_name="report.pdf",
        hash_sha256="a" * 64,
        total_pages=1,
        size_bytes=1024,
        storage_path=path,
    )


def _contexto(
    user_id: UUID = DUENO_ID,
    permissions: tuple[str, ...] = ("documents.delete",),
) -> AuditContext:
    return AuditContext(
        user_id=user_id,
        name="Ana Prueba",
        organization_id=ORG_ID,
        ip="127.0.0.1",
        user_agent="test-agent",
        permissions=Permissions(permissions),
    )


class RepositorioEnMemoria:
    def __init__(self, document: Document | None = None) -> None:
        self.document = document
        self.lecturas = 0
        self.eliminaciones: list[tuple[UUID, str | None, str | None]] = []
        self.error_eliminar: Exception | None = None

    async def get_visible(self, documento_id: UUID) -> Document | None:
        self.lecturas += 1
        return self.document

    async def delete(
        self,
        documento_id: UUID,
        ip: str | None,
        user_agent: str | None,
    ) -> None:
        if self.error_eliminar is not None:
            raise self.error_eliminar
        self.eliminaciones.append((documento_id, ip, user_agent))


class AlmacenamientoEnMemoria:
    def __init__(self, error_eliminar: Exception | None = None) -> None:
        self.error_eliminar = error_eliminar
        self.eliminaciones: list[str] = []
        self.verificaciones: list[str] = []

    async def delete(self, path: str) -> None:
        self.eliminaciones.append(path)
        if self.error_eliminar is not None:
            raise self.error_eliminar

    async def metadata(self, path: str) -> tuple[int, str]:
        self.verificaciones.append(path)
        raise NotFoundError("Objeto ausente")


class AuditoriaEnMemoria:
    def __init__(self) -> None:
        self.eventos: list[EventoAuditoria] = []

    async def register(self, evento: EventoAuditoria) -> None:
        self.eventos.append(evento)


def _caso(
    document: Document | None = None,
    error_storage: Exception | None = None,
) -> tuple[EliminarDocumento, RepositorioEnMemoria, AlmacenamientoEnMemoria, AuditoriaEnMemoria]:
    repo = RepositorioEnMemoria(document if document is not None else _documento())
    storage = AlmacenamientoEnMemoria(error_storage)
    audit = AuditoriaEnMemoria()
    return EliminarDocumento(repo, storage, audit), repo, storage, audit


async def test_deletes_and_verifies_file_before_marking_document() -> None:
    caso, repo, storage, audit = _caso()

    await caso.execute(DOCUMENTO_ID, _contexto())

    assert storage.eliminaciones == [RUTA]
    assert storage.verificaciones == [RUTA]
    assert repo.eliminaciones == [(DOCUMENTO_ID, "127.0.0.1", "test-agent")]
    assert audit.eventos == []  # The success event is inserted inside the RPC.


async def test_storage_is_not_called_without_file() -> None:
    caso, repo, storage, _ = _caso(_documento(path=None))

    await caso.execute(DOCUMENTO_ID, _contexto())

    assert storage.eliminaciones == []
    assert storage.verificaciones == []
    assert len(repo.eliminaciones) == 1


async def test_missing_file_is_considered_deleted() -> None:
    caso, repo, storage, _ = _caso(error_storage=NotFoundError("Not found"))

    await caso.execute(DOCUMENTO_ID, _contexto())

    assert len(repo.eliminaciones) == 1
    assert storage.verificaciones == []


async def test_storage_failure_does_not_mark_document_and_is_audited() -> None:
    caso, repo, storage, audit = _caso(
        error_storage=ServiceUnavailableError("Unavailable"),
    )

    with pytest.raises(UnexpectedError) as error:
        await caso.execute(DOCUMENTO_ID, _contexto())

    assert error.value.http_status == 500
    assert len(storage.eliminaciones) == 3
    assert repo.eliminaciones == []
    assert [evento.action for evento in audit.eventos] == ["document.delete_failed"]


async def test_permission_is_checked_before_querying_document() -> None:
    caso, repo, storage, _ = _caso()

    with pytest.raises(ForbiddenError):
        await caso.execute(DOCUMENTO_ID, _contexto(permissions=()))

    assert repo.lecturas == 0
    assert storage.eliminaciones == []


async def test_analyst_cannot_delete_a_shared_document() -> None:
    caso, repo, storage, _ = _caso()

    with pytest.raises(ForbiddenError):
        await caso.execute(DOCUMENTO_ID, _contexto(user_id=OTRO_ID))

    assert repo.lecturas == 1
    assert storage.eliminaciones == []


async def test_administrator_can_delete_a_document_in_their_organization() -> None:
    caso, repo, storage, _ = _caso()
    admin = _contexto(user_id=OTRO_ID, permissions=("documents.delete", "users.manage"))

    await caso.execute(DOCUMENTO_ID, admin)

    assert storage.eliminaciones == [RUTA]
    assert len(repo.eliminaciones) == 1
