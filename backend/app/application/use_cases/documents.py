"""Use cases for registering, archiving, and downloading private documents."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID, uuid4

from app.application.audit.context import AuditContext
from app.application.dto.reanalysis import AnalysisComparisonDTO, comparison_to_dto
from app.application.use_cases.model_configuration import DEFAULT_OVERLAP
from app.domain.entities.audit import AuditEvent
from app.domain.entities.document import Document
from app.domain.entities.model_engine import (
    DEFAULT_MODEL,
    EngineModel,
    catalog_models,
)
from app.domain.errors import (
    ConflictError,
    DomainError,
    DomainValidationError,
    DuplicateDocumentError,
    FileSizeLimitExceededError,
    ForbiddenError,
    InactiveTemplateError,
    InvalidAnalysisBlocksError,
    InvalidConfigurationError,
    NotFoundError,
    ServiceUnavailableError,
    UnauthenticatedError,
    UnexpectedError,
    UnsupportedFileTypeError,
)
from app.domain.ports.audit import AuditRepository
from app.domain.ports.documents import (
    AnalysisRepository,
    AnalysisToPersist,
    BlockRepository,
    DocumentJobRepository,
    DocumentRepository,
    ListCriteria,
    PrivateFile,
)
from app.domain.ports.model_configuration import EngineConfigurationRepository
from app.domain.ports.reanalysis import AnalysisQuery, CurrentAnalysis
from app.domain.ports.risks import RiskRepository
from app.domain.ports.templates import ExtractionTemplate, TemplateRepository
from app.domain.services.analysis_comparison import ComparableAnalysis, compare_analyses
from app.domain.services.analysis_validation import validate_analysis_result
from app.domain.services.model_configuration import (
    RESERVED_TOKENS,
    TOKENS_PER_PAGE,
    calculate_pages_per_block,
)

ANALYZE_PERMISSION = "documents.analyze"
DOWNLOAD_PERMISSION = "files.download"
VIEW_PERMISSION = "documents.view"
VIEW_ALL_PERMISSION = "analyses.view_all"
DELETE_PERMISSION = "documents.delete"
MANAGE_USERS_PERMISSION = "users.manage"
DOWNLOAD_URL_TTL = 3600
DELETE_RETRIES = 3
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100
MAX_BLOCKS_PER_QUERY = 100


@dataclass(frozen=True)
class RegisterDocumentCommand:
    file_name: str
    hash_sha256: str
    total_pages: int
    size_bytes: int
    type_name_mime: str
    service: str
    service_version: str
    evaluation_name: str
    default_owner_name: str
    default_owner_email: str
    report_date: str | None = None
    due_date: str | None = None
    source_pentest_id: UUID | None = None

    def __init__(
        self,
        file_name: str,
        hash_sha256: str,
        total_pages: int | None = None,
        size_bytes: int = 0,
        type_name_mime: str | None = None,
        service: str = "",
        service_version: str = "",
        evaluation_name: str = "",
        default_owner_name: str = "",
        default_owner_email: str = "",
        report_date: str | None = None,
        due_date: str | None = None,
        source_pentest_id: UUID | None = None,
    ) -> None:
        if total_pages is None or type_name_mime is None:
            raise TypeError("total_pages and type_name_mime are required")
        values = locals()
        for name in (
            "file_name",
            "hash_sha256",
            "total_pages",
            "size_bytes",
            "type_name_mime",
            "service",
            "service_version",
            "evaluation_name",
            "default_owner_name",
            "default_owner_email",
            "report_date",
            "due_date",
            "source_pentest_id",
        ):
            object.__setattr__(self, name, values[name])


@dataclass(frozen=True)
class RegisteredDocumentDTO:
    document_id: UUID
    path: str


@dataclass(frozen=True)
class VerifyDocumentRetryDTO:
    updated: bool


@dataclass(frozen=True)
class VerifyDocumentRetry:
    """Update metadata for a replacement PDF on an unarchived document."""

    documents: DocumentRepository
    maximum_bytes: int = 50 * 1024 * 1024

    async def execute(
        self,
        document_id: UUID,
        file_name: str,
        hash_sha256: str,
        total_pages: int,
        size_bytes: int,
        mime_type: str,
        ctx: AuditContext,
    ) -> VerifyDocumentRetryDTO:
        ctx.require(ANALYZE_PERMISSION)
        if re.fullmatch(r"[0-9a-fA-F]{64}", hash_sha256) is None:
            raise DomainValidationError("The SHA-256 hash must contain 64 hexadecimal characters")
        if total_pages < 1:
            raise DomainValidationError("A PDF must contain at least one page")
        if size_bytes < 1 or size_bytes > self.maximum_bytes:
            raise FileSizeLimitExceededError()
        if mime_type != "application/pdf":
            raise UnsupportedFileTypeError("Only PDF files are supported")
        user_id = _require_uuid(ctx.user_id)
        document = await self.documents.get(user_id, document_id)
        if document is None:
            raise NotFoundError("The document does not exist")
        if document.storage_path is not None:
            raise ConflictError("The document already has an archived PDF")
        if await self.documents.has_analysis(document_id):
            raise ConflictError("A document with an analysis cannot replace its PDF")
        duplicate_id = await self.documents.find_duplicate(user_id, hash_sha256.lower())
        if duplicate_id is not None and duplicate_id != document_id:
            raise DuplicateDocumentError(str(duplicate_id))
        await self.documents.update_pending_metadata(
            user_id,
            document_id,
            _sanitize_name(file_name),
            hash_sha256.lower(),
            total_pages,
            size_bytes,
            mime_type,
        )
        return VerifyDocumentRetryDTO(updated=True)


@dataclass(frozen=True)
class ConfirmedFileDTO:
    document_id: UUID
    path: str
    size_bytes: int
    type_name_mime: str


@dataclass(frozen=True)
class DocumentDownloadDTO:
    signed_url: str
    expires_in: int


@dataclass(frozen=True)
class RegisterDocument:
    documents: DocumentRepository
    audit: AuditRepository
    maximum_bytes: int

    def __init__(
        self,
        documents: DocumentRepository,
        audit: AuditRepository,
        maximum_bytes: int,
    ) -> None:
        object.__setattr__(self, "documents", documents)
        object.__setattr__(self, "audit", audit)
        object.__setattr__(self, "maximum_bytes", maximum_bytes)

    async def execute(
        self,
        cmd: RegisterDocumentCommand,
        ctx: AuditContext,
    ) -> RegisteredDocumentDTO:
        ctx.require(ANALYZE_PERMISSION)
        if cmd.size_bytes > self.maximum_bytes:
            raise FileSizeLimitExceededError(
                f"The file exceeds the {self.maximum_bytes // (1024 * 1024)} MB limit",
            )
        if cmd.size_bytes <= 0:
            raise DomainValidationError("File size must be greater than zero")
        if cmd.type_name_mime != "application/pdf":
            raise UnsupportedFileTypeError()
        if re.fullmatch(r"[0-9a-fA-F]{64}", cmd.hash_sha256) is None:
            raise DomainValidationError("The SHA-256 hash must contain 64 hexadecimal characters")
        if cmd.total_pages < 1:
            raise DomainValidationError("The PDF must contain at least one page")
        fields = {
            "Service": cmd.service,
            "Service version": cmd.service_version,
            "Report name": cmd.evaluation_name,
            "Owner name": cmd.default_owner_name,
            "Owner email": cmd.default_owner_email,
        }
        for label, value in fields.items():
            if not value.strip():
                raise DomainValidationError(f"{label} is required")
            if len(value.strip()) > 255:
                raise DomainValidationError(f"{label} cannot exceed 255 characters")
        if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", cmd.default_owner_email.strip()) is None:
            raise DomainValidationError("Owner email must be a valid email address")
        for label, date_text in (
            ("Report date", cmd.report_date),
            ("Expiration date", cmd.due_date),
        ):
            if date_text is not None:
                try:
                    date.fromisoformat(date_text)
                except ValueError as error:
                    raise DomainValidationError(f"{label} must use YYYY-MM-DD format") from error
        user_id = _require_uuid(ctx.user_id)
        organization_id = _require_uuid(ctx.organization_id)
        existing = await self.documents.find_duplicate(user_id, cmd.hash_sha256.lower())
        if existing is not None:
            raise DuplicateDocumentError(str(existing))

        document_id = uuid4()
        name = _sanitize_name(cmd.file_name)
        document = Document(
            id=document_id,
            user_id=user_id,
            organization_id=organization_id,
            file_name=name,
            hash_sha256=cmd.hash_sha256.lower(),
            total_pages=cmd.total_pages,
            mime_type=cmd.type_name_mime,
            size_bytes=cmd.size_bytes,
            service=cmd.service.strip(),
            service_version=cmd.service_version.strip(),
            evaluation_name=cmd.evaluation_name.strip(),
            default_owner_name=cmd.default_owner_name.strip(),
            default_owner_email=cmd.default_owner_email.strip().lower(),
            report_date=date.fromisoformat(cmd.report_date) if cmd.report_date else None,
            due_date=(date.fromisoformat(cmd.due_date) if cmd.due_date else None),
            source_pentest_id=cmd.source_pentest_id,
        )
        try:
            await self.documents.create(document)
        except ConflictError as error:
            # The unique index is the final safeguard against concurrent records.
            existing = await self.documents.find_duplicate(user_id, document.hash_sha256)
            if existing is None:
                raise error
            raise DuplicateDocumentError(str(existing)) from error

        path = f"{document.organization_id}/{document.user_id}/{document.id}.pdf"
        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action="document.registered",
                entity="document",
                user_id=ctx.user_id,
                organization_id=ctx.organization_id,
                entity_id=document_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return RegisteredDocumentDTO(document_id, path)


@dataclass(frozen=True)
class ConfirmDocumentFile:
    documents: DocumentRepository
    files: PrivateFile
    audit: AuditRepository

    async def execute(
        self,
        document_id: UUID,
        ctx: AuditContext,
    ) -> ConfirmedFileDTO:
        ctx.require(ANALYZE_PERMISSION)
        user_id = _require_uuid(ctx.user_id)
        document = await self.documents.get(user_id, document_id)
        if document is None:
            raise NotFoundError("The document does not exist")
        if document.storage_path is not None:
            # Already archived: return the current state without writing again
            # or duplicating the audit event (CA-10: retries do not duplicate data).
            return ConfirmedFileDTO(
                document_id,
                document.storage_path,
                document.size_bytes,
                document.mime_type,
            )
        path = _path(document)
        actual_size, actual_mime_type = await self.files.metadata(path)
        if actual_size != document.size_bytes:
            raise ConflictError("The file size does not match the record")
        if actual_mime_type != "application/pdf":
            raise ConflictError("The file MIME type is not application/pdf")

        await self.documents.confirm_file(
            user_id,
            document_id,
            path,
            actual_size,
            actual_mime_type,
        )

        # Verify the write: a `PATCH` that affects no rows still returns 204,
        # and the document may have been deleted in the meantime. Without this
        # check, the use case would report an archival that never happened.
        confirmed = await self.documents.get(user_id, document_id)
        if confirmed is None:
            raise NotFoundError("The document no longer exists")
        if confirmed.storage_path != path:
            raise ConflictError("The file could not be archived")

        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action="document.archived",
                entity="document",
                user_id=ctx.user_id,
                organization_id=ctx.organization_id,
                entity_id=document_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return ConfirmedFileDTO(document_id, path, actual_size, actual_mime_type)


@dataclass(frozen=True)
class DownloadDocumentFile:
    documents: DocumentRepository
    files: PrivateFile
    audit: AuditRepository

    async def execute(
        self,
        document_id: UUID,
        ctx: AuditContext,
    ) -> DocumentDownloadDTO:
        ctx.require(DOWNLOAD_PERMISSION)
        document = await self.documents.get_visible(document_id)
        if document is None or document.storage_path is None:
            raise NotFoundError("This document has no archived file")
        url = await self.files.download_url(document.storage_path, DOWNLOAD_URL_TTL)
        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action="document.downloaded",
                entity="document",
                user_id=ctx.user_id,
                organization_id=ctx.organization_id,
                entity_id=document_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return DocumentDownloadDTO(url, DOWNLOAD_URL_TTL)


@dataclass(frozen=True)
class DeleteDocument:
    """Delete the file and then the items that depend on the document."""

    documents: DocumentRepository
    files: PrivateFile
    audit: AuditRepository
    risks: RiskRepository
    response_files: PrivateFile

    async def execute(self, document_id: UUID, ctx: AuditContext) -> None:
        ctx.require(DELETE_PERMISSION)
        user_id = _require_uuid(ctx.user_id)
        document = await self.documents.get_visible(document_id)
        if document is None:
            raise NotFoundError("The document does not exist")

        # Analysts also receive `documents.delete`, but only the owner may
        # delete under that role. `users.manage` identifies an administrator;
        # it must not be inferred from the delete permission.
        if document.user_id != user_id and not ctx.permissions.allows(MANAGE_USERS_PERMISSION):
            raise ForbiddenError("Only the owner or an administrator can delete this document")

        if document.storage_path is not None:
            try:
                await _delete_file_verified(self.files, document.storage_path)
            except DomainError as error:
                message = getattr(error, "detail", None) or str(error)
                await self._record_failure(ctx, document_id, message)
                raise _deletion_failure(
                    error,
                    "Could not delete the document and its file",
                ) from error

        await self._delete_response_files(document_id, ctx)

        try:
            await self.documents.delete(document_id, ctx.ip, ctx.user_agent)
        except DomainError as error:
            await self._record_failure(
                ctx,
                document_id,
                getattr(error, "detail", None) or str(error),
            )
            raise

    async def _delete_response_files(self, document_id: UUID, ctx: AuditContext) -> None:
        """Delete the PDF responses of the report and of its findings.

        The objects live in the `responses` bucket (HU-13). The rows are
        removed by the deletion function, so the paths are read first. A
        failure stops the deletion: the report must not be deleted while its
        response files stay in Storage.

        The deletion of an object is idempotent: an object that is already
        gone counts as deleted, so a failed attempt can be repeated and it
        completes. That is what keeps a partial failure recoverable.
        """
        for path in await self.risks.list_response_file_paths(document_id):
            try:
                await _delete_file_verified(self.response_files, path)
            except DomainError as error:
                message = getattr(error, "detail", None) or str(error)
                await self._record_failure(ctx, document_id, message)
                raise _deletion_failure(
                    error,
                    "Could not delete the document and its response files",
                ) from error

    async def _record_failure(
        self,
        ctx: AuditContext,
        document_id: UUID,
        reason: str,
    ) -> None:
        """Record the failed attempt without storing the private file path."""
        try:
            await self.audit.record(
                AuditEvent(
                    actor=ctx.name or str(ctx.user_id),
                    action="document.delete_failed",
                    entity="document",
                    user_id=ctx.user_id,
                    organization_id=ctx.organization_id,
                    entity_id=document_id,
                    details={"reason": reason},
                    ip=ctx.ip,
                    user_agent=ctx.user_agent,
                ),
            )
        except Exception:
            # Do not hide the primary failure if the audit-log write also fails.
            return


def _deletion_failure(error: DomainError, message: str) -> DomainError:
    """Return the failure of a deletion with the message of the product.

    The status and the machine-readable code of the original are preserved:
    a storage outage stays a 503, because the process has not failed and the
    caller can repeat the deletion, and a denied policy stays a 403. A
    domain error is never re-wrapped as a generic error (`SKILL.md` 12.6).
    """
    if isinstance(error, ServiceUnavailableError):
        return ServiceUnavailableError(message)
    if isinstance(error, ForbiddenError):
        return ForbiddenError(message)
    return UnexpectedError(message, detail=getattr(error, "detail", None) or str(error))


async def _delete_file_verified(files: PrivateFile, path: str) -> None:
    """Retry transient failures and confirm that Storage no longer has the object.

    The failure keeps its semantics: a storage outage stays a
    `ServiceUnavailableError` (503), because the process has not failed and
    the caller can repeat the deletion (`SKILL.md` 12.6).
    """
    for attempt in range(DELETE_RETRIES):
        try:
            await files.delete(path)
            break
        except NotFoundError:
            return
        except ServiceUnavailableError:
            if attempt == DELETE_RETRIES - 1:
                raise
        except DomainError as error:
            raise UnexpectedError(
                "Could not delete the file from storage",
                detail=str(error),
            ) from error
    try:
        await files.metadata(path)
    except NotFoundError:
        return
    except DomainError as error:
        raise _deletion_failure(
            error,
            "Could not verify the deletion of the file",
        ) from error
    raise UnexpectedError("Storage reports that the file still exists")


@dataclass(frozen=True)
class RegisterAnalysisCommand:
    """The browser result in the form used for persistence.

    `chunks` is a list of blocks with their `index`, page range, `summary`,
    and `structured_data` (the block's risks). The input adapter maps the
    names; it is the only layer that knows the browser JSON format.
    """

    document_id: UUID
    template_id: UUID
    template_version: int
    executive_summary: str
    risks: list[dict[str, Any]]
    chunks: list[dict[str, Any]]


@dataclass(frozen=True)
class RegisteredAnalysisDTO:
    """Response returned after persisting the analysis.

    `comparison` compares this result with the previous analysis (CA-07). It
    is `None` when the document had no previous analysis. It is **informational**:
    it does not block or roll back the operation.
    """

    document_id: UUID
    executive_summary: str
    total_chunks: int
    comparison: AnalysisComparisonDTO | None = None

    @property
    def total_blocks(self) -> int:
        return self.total_chunks


@dataclass(frozen=True)
class RegisterAnalysis:
    """Register and persist the analysis result.

    **The client is not a trust boundary** (CA-05): everything the browser
    already validated is revalidated here, and if anything does not comply,
    the whole set is rejected and **nothing** is persisted (CA-04).

    The order is fixed:

    1. the permission (`documents.analyze`), before reading anything (ADR-30),
    2. the document, which has to belong to the actor,
    3. the chosen template: it has to be visible to the organization
       (or to the system) and the result must comply with its schema,
    4. the effective configuration, which states how many chunks are expected
       and with what overlap (ADR-08),
    5. the complete validation,
    6. the persistence, in a single transaction (CA-08).
    """

    documents: DocumentRepository
    templates: TemplateRepository
    configuration: EngineConfigurationRepository
    analysis: AnalysisRepository
    query: AnalysisQuery
    audit: AuditRepository
    available_models: tuple[str, ...] | None = None

    async def execute(
        self,
        cmd: RegisterAnalysisCommand,
        ctx: AuditContext,
    ) -> RegisteredAnalysisDTO:
        ctx.require(ANALYZE_PERMISSION)
        user_id = _require_uuid(ctx.user_id)
        organization_id = _require_uuid(ctx.organization_id)

        document = await self.documents.get(user_id, cmd.document_id)
        if document is None:
            raise NotFoundError("The document does not exist")
        if document.storage_path is None:
            raise ConflictError("Archive the PDF before registering its analysis")
        if document.total_pages < 1:
            raise InvalidAnalysisBlocksError("$document: the document has no pages to analyze")

        # Only an active, visible version is allowed. Organization templates
        # take precedence; the system template is offered only when the
        # organization has no templates of its own.
        visible_rows = await self.templates.list_visible()
        own_rows = [row for row in visible_rows if row.organization_id == organization_id]
        candidates = own_rows or [row for row in visible_rows if row.organization_id is None]
        template = next(
            (
                row
                for row in candidates
                if row.id == cmd.template_id and row.version == cmd.template_version
            ),
            None,
        )
        if template is None or not template.active:
            raise InactiveTemplateError(
                "The selected template does not exist, is inactive, or is not visible"
            )

        # Chunking and model settings come from the effective configuration.
        pages_per_block, overlap, model = await self._configuration(
            user_id,
            organization_id,
        )

        # Revalidate EVERYTHING before persisting (CA-04, CA-05, SP-06 through SP-13).
        validate_analysis_result(
            template_schema=template.schema,
            total_pages=document.total_pages,
            pages_per_chunk=pages_per_block,
            overlap=overlap,
            chunks=cmd.chunks,
            risks=cmd.risks,
        )

        # One transaction for the document, blocks, analysis, and history
        # (CA-08). The document becomes `completed` inside it, so it is marked
        # complete only if the analysis was persisted successfully.
        #
        # Read the previous current analysis **before** saving: it will no
        # longer be current afterward, and is the "previous" comparison (CA-07).
        previous = await self.query.get_current_analysis(document.id)

        await self.analysis.save(
            AnalysisToPersist(
                document_id=document.id,
                template_id=template.id,
                template_version=template.version,
                model=model,
                total_blocks=len(cmd.chunks),
                executive_summary=cmd.executive_summary,
                risks=cmd.risks,
                summaries=_summaries(cmd.chunks),
                chunks=cmd.chunks,
            )
        )

        comparison = _comparison(previous, document.id, template, cmd.risks)

        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action="document.analyzed",
                entity="document",
                user_id=ctx.user_id,
                organization_id=ctx.organization_id,
                entity_id=document.id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return RegisteredAnalysisDTO(
            document_id=document.id,
            executive_summary=cmd.executive_summary,
            total_chunks=len(cmd.chunks),
            comparison=comparison,
        )

    async def _configuration(
        self,
        user_id: UUID,
        organization_id: UUID,
    ) -> tuple[int, int, str]:
        """Return chunking parameters and the model from effective configuration.

        Precedence follows HU-04: `user > organization > default`. This
        logic is repeated here rather than calling the configuration use case,
        because that use case requires `documents.view`, which is not needed
        to register an analysis. An analyst does not need permission to change
        engine configuration.
        """
        row = await self.configuration.get_by_user(user_id)
        if row is None:
            row = await self.configuration.get_by_organization(organization_id)
        if row is not None:
            return row.chunk_size_pages, row.overlap_pages, row.model

        model = self._default_model()
        return (
            calculate_pages_per_block(
                model.context_window,
                RESERVED_TOKENS,
                TOKENS_PER_PAGE,
            ),
            DEFAULT_OVERLAP,
            model.key,
        )

    def _default_model(self) -> EngineModel:
        """Return the system default model using the same rule as HU-04."""
        catalog = catalog_models(self.available_models)
        for model in catalog:
            if model.key == DEFAULT_MODEL:
                return model
        if catalog:
            return catalog[0]
        raise InvalidConfigurationError("The model catalog is empty: there is no model to use")


def _comparison(
    previous: CurrentAnalysis | None,
    document_id: UUID,
    template: ExtractionTemplate,
    risks: list[dict[str, Any]],
) -> AnalysisComparisonDTO | None:
    """Compare the previous analysis with the new one (CA-07).

    There is no comparison without a previous analysis: this is the
    document's first analysis, so there is nothing to compare against. The
    comparison is **informational**: it reports fewer detected fields but
    does not block or roll back the new result.
    """
    if previous is None:
        return None
    return comparison_to_dto(
        compare_analyses(
            ComparableAnalysis(
                document_id=previous.document_id,
                template_id=previous.template_id,
                template_version=previous.template_version,
                risks=previous.risks,
            ),
            ComparableAnalysis(
                document_id=document_id,
                template_id=template.id,
                template_version=template.version,
                risks=risks,
            ),
        ),
    )


def _summaries(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return a per-block summary with `index`, `pages`, `summary`, and risks.

    `pages` is a textual range (`"1-3"`), as required by the artifact
    format (`SKILL.md` 10.5). `structured_data` contains the block's
    structured items: the risks it produced.
    """
    return [
        {
            "index": chunk["index"],
            "pages": f"{chunk['start_page']}-{chunk['end_page']}",
            "summary": chunk["summary"],
            "structured_data": chunk.get("structured_data", []),
        }
        for chunk in chunks
    ]


def _require_uuid(value: UUID | None) -> UUID:
    if value is None:
        raise UnauthenticatedError()
    return value


# ---------------------------------------------------------------------------
# HU-09: querying results.
#
# The **DTO** is the security boundary: output must not include `user_id`,
# `sha256_hash`, `file_path` (the private-bucket path), or the internal
# `organization_id`.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ListingFilters:
    """Listing filters as received from the URL."""

    page: int = 1
    size: int = DEFAULT_PAGE_SIZE
    status: str = "all"
    scope: str = "organization"
    template_id: UUID | None = None


@dataclass(frozen=True)
class ListedDocumentDTO:
    """A document in the listing."""

    document_id: UUID
    file_name: str
    total_pages: int
    status: str
    error_message: str | None
    has_file: bool
    created_at: datetime | None
    job: JobDTO | None = None
    service: str | None = None
    service_version: str | None = None
    evaluation_name: str | None = None
    default_owner_name: str | None = None
    default_owner_email: str | None = None
    report_date: date | None = None
    due_date: date | None = None
    source_pentest_id: UUID | None = None


@dataclass(frozen=True)
class JobDTO:
    """The document's latest job and its progress."""

    status: str
    progress: int
    current_step: str | None
    duration_ms: int | None
    error_message: str | None


@dataclass(frozen=True)
class DocumentPageDTO:
    """A page of documents and the metadata required by the UI."""

    documents: list[ListedDocumentDTO]
    page: int
    size: int
    total: int

    @property
    def total_pages(self) -> int:
        if self.size <= 0:
            return 0
        return -(-self.total // self.size)

    @property
    def has_next(self) -> bool:
        return self.page < self.total_pages

    @property
    def has_previous(self) -> bool:
        return self.page > 1


@dataclass(frozen=True)
class DocumentDetailDTO:
    """Document details, status, and progress."""

    document_id: UUID
    file_name: str
    total_pages: int
    status: str
    error_message: str | None
    has_file: bool
    created_at: datetime | None
    job: JobDTO | None = None
    service: str | None = None
    service_version: str | None = None
    evaluation_name: str | None = None
    default_owner_name: str | None = None
    default_owner_email: str | None = None
    report_date: date | None = None
    due_date: date | None = None
    source_pentest_id: UUID | None = None


@dataclass(frozen=True)
class BlockSummaryDTO:
    """A block summary: its index, page range, and summary text."""

    index: int
    pages: str
    summary: str


@dataclass(frozen=True)
class DocumentAnalysisDTO:
    """A document analysis in the API response format."""

    document_id: UUID
    total_chunks: int
    executive_summary: str | None
    risks: list[dict[str, Any]]
    summaries: list[BlockSummaryDTO]
    template_version: int | None
    template_name: str | None = None
    analyzed_at: datetime | None = None


@dataclass(frozen=True)
class DocumentBlockDTO:
    """A document block: its range, summary, and items."""

    index: int
    pages: str
    summary: str
    items: list[dict[str, Any]]


@dataclass(frozen=True)
class DocumentBlocksDTO:
    """A page of blocks and its metadata."""

    chunks: list[DocumentBlockDTO]
    page: int
    size: int
    total: int

    @property
    def total_pages(self) -> int:
        if self.size <= 0:
            return 0
        return -(-self.total // self.size)

    @property
    def has_next(self) -> bool:
        return self.page < self.total_pages

    @property
    def has_previous(self) -> bool:
        return self.page > 1


@dataclass(frozen=True)
class ListDocuments:
    """List documents visible to the requester."""

    documents: DocumentRepository
    jobs: DocumentJobRepository

    async def execute(
        self,
        filters: ListingFilters,
        ctx: AuditContext,
    ) -> DocumentPageDTO:
        ctx.require(VIEW_PERMISSION)
        user_id = _require_uuid(ctx.user_id)
        organization_id = _require_uuid(ctx.organization_id)
        page = max(1, filters.page)
        size = min(max(1, filters.size), MAX_PAGE_SIZE)

        # The permission determines the scope: without `analyses.view_all`, an
        # organization request returns **the user's own list**, not an error (SP-04).
        organization_scope = filters.scope == "organization" and ctx.permissions.allows(
            VIEW_ALL_PERMISSION
        )
        criteria = ListCriteria(
            page=page,
            size=size,
            status=None if filters.status == "all" else filters.status,
            user_id=None if organization_scope else user_id,
            organization_id=organization_id if organization_scope else None,
            template_id=filters.template_id,
        )
        result = await self.documents.list_page(criteria)

        documents: list[ListedDocumentDTO] = []
        for document in result.documents:
            job = None
            if document.status == "in_progress":
                latest = await self.jobs.get_latest_job(document.id)
                if latest is not None:
                    job = JobDTO(
                        status=latest.status,
                        progress=latest.progress,
                        current_step=latest.current_step,
                        duration_ms=latest.duration_ms,
                        error_message=latest.error_message,
                    )
            documents.append(
                ListedDocumentDTO(
                    document_id=document.id,
                    file_name=document.file_name,
                    total_pages=document.total_pages,
                    status=document.status,
                    error_message=document.error_message,
                    has_file=document.storage_path is not None,
                    created_at=document.created_at,
                    job=job,
                    service=document.service,
                    service_version=document.service_version,
                    evaluation_name=document.evaluation_name,
                    default_owner_name=document.default_owner_name,
                    default_owner_email=document.default_owner_email,
                    report_date=document.report_date,
                    due_date=document.due_date,
                    source_pentest_id=document.source_pentest_id,
                )
            )
        return DocumentPageDTO(
            documents=documents,
            page=page,
            size=size,
            total=result.total,
        )


@dataclass(frozen=True)
class GetDocumentDetail:
    """Return document details."""

    documents: DocumentRepository
    jobs: DocumentJobRepository

    async def execute(
        self,
        document_id: UUID,
        ctx: AuditContext,
    ) -> DocumentDetailDTO:
        ctx.require(VIEW_PERMISSION)
        document = await self.documents.get_visible(document_id)
        if document is None:
            # Return 404 for documents in another organization too: the response
            # must not confirm whether that identifier exists (SP-02).
            raise NotFoundError("The document does not exist")
        latest = await self.jobs.get_latest_job(document_id)
        job = (
            JobDTO(
                status=latest.status,
                progress=latest.progress,
                current_step=latest.current_step,
                duration_ms=latest.duration_ms,
                error_message=latest.error_message,
            )
            if latest is not None
            else None
        )
        return DocumentDetailDTO(
            document_id=document.id,
            file_name=document.file_name,
            total_pages=document.total_pages,
            status=document.status,
            error_message=document.error_message,
            has_file=document.storage_path is not None,
            created_at=document.created_at,
            job=job,
            service=document.service,
            service_version=document.service_version,
            evaluation_name=document.evaluation_name,
            default_owner_name=document.default_owner_name,
            default_owner_email=document.default_owner_email,
            report_date=document.report_date,
            due_date=document.due_date,
            source_pentest_id=document.source_pentest_id,
        )


@dataclass(frozen=True)
class GetDocumentAnalysis:
    """Return a document's persisted analysis."""

    documents: DocumentRepository
    analysis: AnalysisRepository

    async def execute(
        self,
        document_id: UUID,
        ctx: AuditContext,
    ) -> DocumentAnalysisDTO:
        ctx.require(VIEW_PERMISSION)
        document = await self.documents.get_visible(document_id)
        if document is None:
            raise NotFoundError("The document does not exist")
        stored = await self.analysis.get(document_id)
        if stored is None:
            # The document has no analysis yet: return 404, never an empty
            # analysis (SP-11 and SP-12).
            raise NotFoundError("The document has no analysis yet")
        return DocumentAnalysisDTO(
            document_id=stored.document_id,
            total_chunks=stored.total_blocks,
            executive_summary=stored.executive_summary,
            risks=stored.risks,
            summaries=[
                BlockSummaryDTO(
                    index=summary.index,
                    pages=summary.pages,
                    summary=summary.summary,
                )
                for summary in stored.summaries
            ],
            template_version=stored.template_version,
            template_name=stored.template_name,
            analyzed_at=stored.analyzed_at,
        )


@dataclass(frozen=True)
class GetDocumentBlocks:
    """Return document blocks and the page each item came from (CA-09)."""

    documents: DocumentRepository
    chunks: BlockRepository

    async def execute(
        self,
        document_id: UUID,
        page: int,
        size: int,
        ctx: AuditContext,
    ) -> DocumentBlocksDTO:
        ctx.require(VIEW_PERMISSION)
        document = await self.documents.get_visible(document_id)
        if document is None:
            raise NotFoundError("The document does not exist")
        adjusted_page = max(1, page)
        adjusted_size = min(max(1, size), MAX_BLOCKS_PER_QUERY)
        result = await self.chunks.list_page(
            document_id,
            adjusted_page,
            adjusted_size,
        )
        return DocumentBlocksDTO(
            chunks=[
                DocumentBlockDTO(
                    index=chunk.index,
                    pages=chunk.pages,
                    summary=chunk.summary,
                    items=chunk.data,
                )
                for chunk in result.chunks
            ],
            page=adjusted_page,
            size=adjusted_size,
            total=result.total,
        )


def _path(document: Document) -> str:
    return f"{document.organization_id}/{document.user_id}/{document.id}.pdf"


def _sanitize_name(name: str) -> str:
    """Treat the client-provided name as metadata, never as an object name.

    Remove control characters, path separators, and `..` sequences: a
    client-provided name may contain a path (`../../etc/passwd.pdf`), which
    must not be stored in the row (CE-01). The backend generates the object
    name: `{document_id}.pdf`.
    """
    cleaned = re.sub(r"[\x00-\x1f\x7f]+", "", name)
    cleaned = re.sub(r"[/\\]+", "", cleaned)
    cleaned = cleaned.replace("..", "")
    cleaned = cleaned.strip()
    return (cleaned or "document.pdf")[:255]
