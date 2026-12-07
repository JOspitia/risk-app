"""Document deletion respects permissions and the storage-before-database order (HU-12)."""

from __future__ import annotations

from uuid import UUID

import pytest

from app.application.audit.context import AuditContext
from app.application.use_cases.documents import DeleteDocument
from app.domain.entities.audit import AuditEvent
from app.domain.entities.document import Document
from app.domain.errors import (
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

DOCUMENT_ID = UUID("d81a0000-0000-4000-8000-000000000002")
OWNER_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
OTHER_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf8")
ORG_ID = UUID("c41a0000-0000-4000-8000-000000000001")
PATH = f"{ORG_ID}/{OWNER_ID}/{DOCUMENT_ID}.pdf"


def _document(path: str | None = PATH) -> Document:
    return Document(
        id=DOCUMENT_ID,
        user_id=OWNER_ID,
        organization_id=ORG_ID,
        file_name="report.pdf",
        hash_sha256="a" * 64,
        total_pages=1,
        size_bytes=1024,
        storage_path=path,
    )


def _context(
    user_id: UUID = OWNER_ID,
    permissions: tuple[str, ...] = ("documents.delete",),
) -> AuditContext:
    return AuditContext(
        user_id=user_id,
        name="Ana Test",
        organization_id=ORG_ID,
        ip="127.0.0.1",
        user_agent="test-agent",
        permissions=Permissions(permissions),
    )


class InMemoryRepository:
    def __init__(self, document: Document | None = None) -> None:
        self.document = document
        self.reads = 0
        self.deletions: list[tuple[UUID, str | None, str | None]] = []
        self.delete_error: Exception | None = None

    async def get_visible(self, document_id: UUID) -> Document | None:
        self.reads += 1
        return self.document

    async def delete(
        self,
        document_id: UUID,
        ip: str | None,
        user_agent: str | None,
    ) -> None:
        if self.delete_error is not None:
            raise self.delete_error
        self.deletions.append((document_id, ip, user_agent))


class InMemoryStorage:
    def __init__(self, delete_error: Exception | None = None) -> None:
        self.delete_error = delete_error
        self.deletions: list[str] = []
        self.attempts: list[str] = []
        self.verifications: list[str] = []

    async def delete(self, path: str) -> None:
        # The attempt is recorded apart from the deletion: a test can tell
        # "the object was removed" from "the storage refused".
        self.attempts.append(path)
        if self.delete_error is not None:
            raise self.delete_error
        self.deletions.append(path)

    async def metadata(self, path: str) -> tuple[int, str]:
        self.verifications.append(path)
        raise NotFoundError("Object missing")


class InMemoryRisks:
    """The PDF responses of the report and of its findings."""

    def __init__(self, paths: list[str]) -> None:
        self.paths = paths
        self.reads = 0

    async def list_response_file_paths(self, document_id: UUID) -> list[str]:
        self.reads += 1
        return list(self.paths)


class InMemoryAudit:
    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    async def record(self, event: AuditEvent) -> None:
        self.events.append(event)


def _use_case(
    document: Document | None = None,
    error_storage: Exception | None = None,
) -> tuple[DeleteDocument, InMemoryRepository, InMemoryStorage, InMemoryAudit]:
    repo = InMemoryRepository(document if document is not None else _document())
    storage = InMemoryStorage(error_storage)
    audit = InMemoryAudit()
    # The response adapters are required: a deletion that cannot reach the
    # response files must fail, not skip them silently.
    use_case = DeleteDocument(
        repo,
        storage,
        audit,
        risks=InMemoryRisks([]),
        response_files=InMemoryStorage(),
    )
    return use_case, repo, storage, audit


async def test_deletes_and_verifies_file_before_marking_document() -> None:
    use_case, repo, storage, audit = _use_case()

    await use_case.execute(DOCUMENT_ID, _context())

    assert storage.deletions == [PATH]
    assert storage.verifications == [PATH]
    assert repo.deletions == [(DOCUMENT_ID, "127.0.0.1", "test-agent")]
    assert audit.events == []  # The success event is inserted inside the RPC.


async def test_storage_is_not_called_without_file() -> None:
    use_case, repo, storage, _ = _use_case(_document(path=None))

    await use_case.execute(DOCUMENT_ID, _context())

    assert storage.deletions == []
    assert storage.verifications == []
    assert len(repo.deletions) == 1


async def test_missing_file_is_considered_deleted() -> None:
    use_case, repo, storage, _ = _use_case(error_storage=NotFoundError("Not found"))

    await use_case.execute(DOCUMENT_ID, _context())

    assert len(repo.deletions) == 1
    assert storage.verifications == []


async def test_storage_failure_does_not_mark_document_and_is_audited() -> None:
    """A storage outage answers 503, and nothing is deleted (SKILL.md 12.6)."""
    use_case, repo, storage, audit = _use_case(
        error_storage=ServiceUnavailableError("Storage did not respond"),
    )

    with pytest.raises(ServiceUnavailableError) as error:
        await use_case.execute(DOCUMENT_ID, _context())

    assert error.value.http_status == 503
    assert error.value.code == "service_unavailable"
    assert storage.attempts == [PATH, PATH, PATH]
    # Nothing was removed: the failure happened before the object was deleted.
    assert storage.deletions == []
    assert repo.deletions == []
    assert [event.action for event in audit.events] == ["document.delete_failed"]
    assert audit.events[0].details == {"reason": "Storage did not respond"}


async def test_permission_is_checked_before_querying_document() -> None:
    use_case, repo, storage, _ = _use_case()

    with pytest.raises(ForbiddenError):
        await use_case.execute(DOCUMENT_ID, _context(permissions=()))

    assert repo.reads == 0
    assert storage.deletions == []


async def test_analyst_cannot_delete_a_shared_document() -> None:
    use_case, repo, storage, _ = _use_case()

    with pytest.raises(ForbiddenError):
        await use_case.execute(DOCUMENT_ID, _context(user_id=OTHER_ID))

    assert repo.reads == 1
    assert storage.deletions == []


async def test_administrator_can_delete_a_document_in_their_organization() -> None:
    use_case, repo, storage, _ = _use_case()
    admin = _context(user_id=OTHER_ID, permissions=("documents.delete", "users.manage"))

    await use_case.execute(DOCUMENT_ID, admin)

    assert storage.deletions == [PATH]
    assert len(repo.deletions) == 1


def _use_case_with_responses(
    paths: list[str],
    response_error: Exception | None = None,
) -> tuple[DeleteDocument, InMemoryRepository, InMemoryStorage, InMemoryAudit, InMemoryStorage]:
    repo = InMemoryRepository(_document())
    storage = InMemoryStorage()
    audit = InMemoryAudit()
    responses = InMemoryStorage(response_error)
    use_case = DeleteDocument(
        repo,
        storage,
        audit,
        risks=InMemoryRisks(paths),
        response_files=responses,
    )
    return use_case, repo, storage, audit, responses


async def test_response_files_are_deleted_before_the_document_is_removed() -> None:
    """A report carries PDF responses; they must not survive its deletion."""
    use_case, repo, _storage, _audit, responses = _use_case_with_responses(
        [f"{OWNER_ID}/pentest/{DOCUMENT_ID}/a.pdf", f"{OWNER_ID}/{OWNER_ID}/b.pdf"]
    )

    await use_case.execute(DOCUMENT_ID, _context())

    assert responses.deletions == [
        f"{OWNER_ID}/pentest/{DOCUMENT_ID}/a.pdf",
        f"{OWNER_ID}/{OWNER_ID}/b.pdf",
    ]
    assert len(repo.deletions) == 1


async def test_a_failing_response_file_stops_the_deletion_and_is_audited() -> None:
    """A storage outage on a response file answers 503 and keeps the report."""
    use_case, repo, _storage, audit, responses = _use_case_with_responses(
        [f"{OWNER_ID}/pentest/{DOCUMENT_ID}/a.pdf"],
        response_error=ServiceUnavailableError("Storage did not respond"),
    )

    with pytest.raises(ServiceUnavailableError) as error:
        await use_case.execute(DOCUMENT_ID, _context())

    assert error.value.http_status == 503
    assert error.value.code == "service_unavailable"
    assert repo.deletions == []
    # The object was never removed, and the report is still there.
    assert responses.deletions == []
    assert responses.attempts == [
        f"{OWNER_ID}/pentest/{DOCUMENT_ID}/a.pdf",
        f"{OWNER_ID}/pentest/{DOCUMENT_ID}/a.pdf",
        f"{OWNER_ID}/pentest/{DOCUMENT_ID}/a.pdf",
    ]
    assert any(event.action == "document.delete_failed" for event in audit.events)
    assert audit.events[0].details == {"reason": "Storage did not respond"}


async def test_a_failed_deletion_can_be_repeated_and_it_completes() -> None:
    """A partial failure is recoverable: the second attempt finishes the deletion.

    The deletion of an object is idempotent — an object that is already gone
    counts as deleted — so a failure of the storage does not leave the
    document in a state from which it can never be deleted.
    """
    repo = InMemoryRepository(_document())
    storage = InMemoryStorage()
    audit = InMemoryAudit()
    responses = InMemoryStorage()
    use_case = DeleteDocument(
        repo,
        storage,
        audit,
        risks=InMemoryRisks([f"{OWNER_ID}/pentest/{DOCUMENT_ID}/a.pdf"]),
        response_files=responses,
    )

    # The first attempt fails: the storage refuses the response file.
    responses.delete_error = ServiceUnavailableError("Storage did not respond")
    with pytest.raises(ServiceUnavailableError):
        await use_case.execute(DOCUMENT_ID, _context())
    assert repo.deletions == []

    # The second attempt succeeds, and the document is deleted.
    responses.delete_error = None
    await use_case.execute(DOCUMENT_ID, _context())

    assert responses.deletions == [f"{OWNER_ID}/pentest/{DOCUMENT_ID}/a.pdf"]
    assert len(repo.deletions) == 1
