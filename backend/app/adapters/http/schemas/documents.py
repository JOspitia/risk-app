"""HTTP contracts for document upload, storage, and analysis."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import AliasChoices, ConfigDict, Field

from app.adapters.http.schemas.base import ApiModel
from app.adapters.http.schemas.reanalysis import ComparisonResource
from app.application.use_cases.documents import (
    ConfirmedFileDTO,
    DocumentAnalysisDTO,
    DocumentBlocksDTO,
    DocumentDetailDTO,
    DocumentDownloadDTO,
    DocumentPageDTO,
    JobDTO,
    ListedDocumentDTO,
    RegisterAnalysisCommand,
    RegisterDocumentCommand,
    RegisteredAnalysisDTO,
    RegisteredDocumentDTO,
    VerifyDocumentRetryDTO,
)


class RegisterDocumentRequest(ApiModel):
    """Metadata calculated by the browser; the PDF is not received here."""

    model_config = ConfigDict(extra="ignore")

    file_name: str = Field(min_length=1, max_length=1024)
    sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    total_pages: int = Field(ge=1)
    size_bytes: int = Field(gt=0)
    mime_type: str = "application/pdf"
    service: str = Field(min_length=1, max_length=255)
    service_version: str = Field(min_length=1, max_length=100)
    evaluation_name: str = Field(min_length=1, max_length=255)
    default_owner_name: str = Field(min_length=1, max_length=255)
    default_owner_email: str = Field(min_length=3, max_length=255)
    report_date: date | None = None
    due_date: date | None = None
    source_pentest_id: UUID | None = None

    def to_command(self) -> RegisterDocumentCommand:
        return RegisterDocumentCommand(
            file_name=self.file_name,
            hash_sha256=self.sha256,
            total_pages=self.total_pages,
            size_bytes=self.size_bytes,
            type_name_mime=self.mime_type,
            service=self.service,
            service_version=self.service_version,
            evaluation_name=self.evaluation_name,
            default_owner_name=self.default_owner_name,
            default_owner_email=self.default_owner_email,
            report_date=self.report_date.isoformat() if self.report_date else None,
            due_date=(self.due_date.isoformat() if self.due_date else None),
            source_pentest_id=self.source_pentest_id,
        )


class VerifyRetryRequest(ApiModel):
    sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    file_name: str = Field(min_length=1, max_length=1024)
    total_pages: int = Field(ge=1)
    size_bytes: int = Field(gt=0)
    mime_type: str = "application/pdf"


class EnglishApiResource(ApiModel):
    """Serialize response resources with their public English aliases."""

    model_config = ConfigDict(serialize_by_alias=True)


class VerifyRetryResource(EnglishApiResource):
    updated: bool

    @classmethod
    def from_dto(cls, dto: VerifyDocumentRetryDTO) -> VerifyRetryResource:
        return cls(updated=dto.updated)


class RegisteredDocumentResource(EnglishApiResource):
    document_id: UUID
    path: str

    @classmethod
    def from_dto(cls, dto: RegisteredDocumentDTO) -> RegisteredDocumentResource:
        return cls(
            document_id=dto.document_id,
            path=dto.path,
        )


class ConfirmedFileResource(EnglishApiResource):
    document_id: UUID
    path: str
    size_bytes: int
    mime_type: str

    @classmethod
    def from_dto(cls, dto: ConfirmedFileDTO) -> ConfirmedFileResource:
        return cls(
            document_id=dto.document_id,
            path=dto.path,
            size_bytes=dto.size_bytes,
            mime_type=dto.type_name_mime,
        )


class DocumentDownloadResource(EnglishApiResource):
    signed_url: str
    expires_in: int

    @classmethod
    def from_dto(cls, dto: DocumentDownloadDTO) -> DocumentDownloadResource:
        return cls(signed_url=dto.signed_url, expires_in=dto.expires_in)


class EvidenceRequest(ApiModel):
    """Location of the risk in the document.

    Without pages, the risk cannot be verified: the user cannot check it
    without rereading the entire document.
    """

    model_config = ConfigDict(extra="ignore")

    pages: list[int] = Field(default_factory=list)
    quote: str = ""


class RiskRequest(ApiModel):
    """A browser-produced risk: our wrapper and template-defined data.

    `data` is what the template defines (PP-13); the rest is ours
    (`docs/ANALYSIS-RESULT-CONTRACT.md`).
    """

    model_config = ConfigDict(extra="ignore")

    key: str = ""
    title: str = ""
    description: str = ""
    data: dict[str, Any] = Field(default_factory=dict)
    evidence: EvidenceRequest = Field(default_factory=EvidenceRequest)
    confidence: str = ""

    def to_risk(self) -> dict[str, Any]:
        """A risk in the form used for validation and persistence."""
        return {
            "key": self.key,
            "title": self.title,
            "description": self.description,
            "data": self.data,
            "evidence": {
                "pages": list(self.evidence.pages),
                "quote": self.evidence.quote,
            },
            "confidence": self.confidence,
        }


class BlockRequest(ApiModel):
    """A browser-produced block: its range, summary, and extracted risks.

    The browser also sends `text`: the text of the block. It is received and
    **discarded**: the server does not store document text, and the text is
    not part of the result (`SKILL.md` 10.5).
    """

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    index: int = Field(
        default=0,
        validation_alias=AliasChoices("index", "chunk_index"),
    )
    start_page: int = Field(
        default=0,
        validation_alias=AliasChoices("start_page", "startPage"),
    )
    end_page: int = Field(
        default=0,
        validation_alias=AliasChoices("end_page", "endPage"),
    )
    summary: str = ""
    text: str | None = None
    risks: list[RiskRequest] = Field(default_factory=list)
    structured_data: list[RiskRequest] | None = None

    def to_block(self) -> dict[str, Any]:
        """Return the block in the form used for validation and persistence.

        `structured_data` contains the block's risks: this is what the
        browser produces per block and what the `blocks.structured_data`
        column stores.
        """
        source = self.risks if self.risks else (self.structured_data or [])
        return {
            "index": self.index,
            "start_page": self.start_page,
            "end_page": self.end_page,
            "summary": self.summary,
            "structured_data": [risk.to_risk() for risk in source],
        }


class RegisterAnalysisRequest(ApiModel):
    """The result of the browser pipeline.

    The browser produces `summary` and `risks` per block; the column has a
    different name (`structured_data`), which `to_block` maps.

    The block list accepts both names used by the two clients: `chunks` (the
    `AnalysisResult` form) and `summaries` (the HTTP request form). Both
    contain the same data: index, page range, summary, and risks.

    The block page range is accepted in camelCase (as produced by the browser)
    and snake_case (as used by the rest of the API).
    """

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    template_id: UUID
    template_version: int = 1
    executive_summary: str = ""
    risks: list[RiskRequest] = Field(default_factory=list)
    chunks: list[BlockRequest] = Field(default_factory=list)
    summaries: list[BlockRequest] = Field(default_factory=list)
    total_chunks: int | None = None

    def to_command(self, document_id: UUID) -> RegisterAnalysisCommand:
        """Map to the use-case command in the validated form.

        `total_chunks` is **not** used: the server counts the blocks because
        it knows how many were expected (SP-06).
        """
        chunks = self.chunks if self.chunks else self.summaries
        return RegisterAnalysisCommand(
            document_id=document_id,
            template_id=self.template_id,
            template_version=self.template_version,
            executive_summary=self.executive_summary,
            risks=[risk.to_risk() for risk in self.risks],
            chunks=[chunk.to_block() for chunk in chunks],
        )


class RegisteredAnalysisResource(EnglishApiResource):
    """Response returned after persisting the analysis.

    `comparison` is the comparison with the previous analysis (CA-07): it is
    `null` when the document had no previous analysis.
    """

    document_id: UUID
    executive_summary: str
    total_chunks: int
    comparison: ComparisonResource | None = None

    @classmethod
    def from_dto(cls, dto: RegisteredAnalysisDTO) -> RegisteredAnalysisResource:
        return cls(
            document_id=dto.document_id,
            executive_summary=dto.executive_summary,
            total_chunks=dto.total_chunks,
            comparison=(ComparisonResource.from_dto(dto.comparison) if dto.comparison else None),
        )


class JobResource(EnglishApiResource):
    """The document's latest job and its progress."""

    status: str
    progress: int
    current_step: str | None = None
    duration_ms: int | None = None
    error_message: str | None = None

    @classmethod
    def from_dto(cls, dto: JobDTO | None) -> JobResource | None:
        if dto is None:
            return None
        return cls(
            status=dto.status,
            progress=dto.progress,
            current_step=dto.current_step,
            duration_ms=dto.duration_ms,
            error_message=dto.error_message,
        )


class DocumentListResource(EnglishApiResource):
    """A document in the listing.

    `has_file` is exposed instead of `file_path`: the private bucket
    path is not exposed by the API (CA-14).
    """

    document_id: UUID
    file_name: str
    total_pages: int
    status: str
    error_message: str | None = None
    has_file: bool
    created_at: datetime | None = None
    job: JobResource | None = None
    service: str | None = None
    service_version: str | None = None
    evaluation_name: str | None = None
    default_owner_name: str | None = None
    default_owner_email: str | None = None
    report_date: date | None = None
    due_date: date | None = None
    source_pentest_id: UUID | None = None

    @classmethod
    def from_dto(cls, dto: ListedDocumentDTO) -> DocumentListResource:
        return cls(
            document_id=dto.document_id,
            file_name=dto.file_name,
            total_pages=dto.total_pages,
            status=dto.status,
            error_message=dto.error_message,
            has_file=dto.has_file,
            created_at=dto.created_at,
            job=JobResource.from_dto(dto.job),
            service=dto.service,
            service_version=dto.service_version,
            evaluation_name=dto.evaluation_name,
            default_owner_name=dto.default_owner_name,
            default_owner_email=dto.default_owner_email,
            report_date=dto.report_date,
            due_date=dto.due_date,
            source_pentest_id=dto.source_pentest_id,
        )


class DocumentPageResource(EnglishApiResource):
    """Documents on the page.

    Page metadata is carried in the envelope alongside `data` (`SKILL.md` 8):
    a client that receives only the array cannot render pagination controls
    without a second request.
    """

    documents: list[DocumentListResource]

    @classmethod
    def from_dto(cls, dto: DocumentPageDTO) -> DocumentPageResource:
        return cls(
            documents=[DocumentListResource.from_dto(document) for document in dto.documents],
        )


class DocumentDetailResource(EnglishApiResource):
    """Document details, status, and progress."""

    document_id: UUID
    file_name: str
    total_pages: int
    status: str
    error_message: str | None = None
    has_file: bool
    created_at: datetime | None = None
    job: JobResource | None = None
    service: str | None = None
    service_version: str | None = None
    evaluation_name: str | None = None
    default_owner_name: str | None = None
    default_owner_email: str | None = None
    report_date: date | None = None
    due_date: date | None = None
    source_pentest_id: UUID | None = None

    @classmethod
    def from_dto(cls, dto: DocumentDetailDTO) -> DocumentDetailResource:
        return cls(
            document_id=dto.document_id,
            file_name=dto.file_name,
            total_pages=dto.total_pages,
            status=dto.status,
            error_message=dto.error_message,
            has_file=dto.has_file,
            created_at=dto.created_at,
            job=JobResource.from_dto(dto.job),
            service=dto.service,
            service_version=dto.service_version,
            evaluation_name=dto.evaluation_name,
            default_owner_name=dto.default_owner_name,
            default_owner_email=dto.default_owner_email,
            report_date=dto.report_date,
            due_date=dto.due_date,
            source_pentest_id=dto.source_pentest_id,
        )


class BlockSummaryResource(EnglishApiResource):
    """A block summary: its index, page range, and summary text."""

    index: int
    pages: str
    summary: str


class EvidenceResource(EnglishApiResource):
    """Public risk evidence, without fields outside the contract."""

    model_config = ConfigDict(extra="ignore")

    pages: list[int] = Field(default_factory=list)
    quote: str = ""


class AnalysisRiskResource(EnglishApiResource):
    """Public risk representation; excludes all internal columns.

    The name is distinct from the risk-management `RiskResource` in
    `schemas/risks.py`: two schemas with the same name would be exported with
    module prefixes and the plain name would disappear from the contract.
    """

    model_config = ConfigDict(extra="ignore")

    key: str
    title: str
    description: str
    data: dict[str, Any] = Field(default_factory=dict)
    evidence: EvidenceResource = Field(default_factory=EvidenceResource)
    confidence: str | None = None


class AnalysisResource(EnglishApiResource):
    """Analysis data visible to the client: the security boundary.

    It does not expose `user_id`, `sha256`, `file_path`, or the internal
    `organization_id` (HU-09, section 6). `template_id` and `model` are also
    excluded: `template_name` tells the reader which template was used without
    exposing an internal identifier or technical detail.

    `template_name` is `null` when the template is not visible to the actor or
    no longer exists, and `analyzed_at` is `null` when the timestamp is unknown.
    """

    document_id: UUID
    total_chunks: int
    executive_summary: str | None = None
    risks: list[AnalysisRiskResource]
    summaries: list[BlockSummaryResource]
    template_version: int | None = None
    template_name: str | None = None
    analyzed_at: datetime | None = None

    @classmethod
    def from_dto(cls, dto: DocumentAnalysisDTO) -> AnalysisResource:
        return cls(
            document_id=dto.document_id,
            total_chunks=dto.total_chunks,
            executive_summary=dto.executive_summary,
            risks=[AnalysisRiskResource.model_validate(risk) for risk in dto.risks],
            summaries=[
                BlockSummaryResource(
                    index=summary.index,
                    pages=summary.pages,
                    summary=summary.summary,
                )
                for summary in dto.summaries
            ],
            template_version=dto.template_version,
            template_name=dto.template_name,
            analyzed_at=dto.analyzed_at,
        )


class BlockResource(EnglishApiResource):
    """A document block: its range, summary, and data."""

    index: int
    pages: str
    summary: str
    data: list[AnalysisRiskResource]


class DocumentBlocksResource(EnglishApiResource):
    """Blocks on the page. Metadata is included in the envelope."""

    chunks: list[BlockResource]

    @classmethod
    def from_dto(cls, dto: DocumentBlocksDTO) -> DocumentBlocksResource:
        return cls(
            chunks=[
                BlockResource(
                    index=chunk.index,
                    pages=chunk.pages,
                    summary=chunk.summary,
                    data=[AnalysisRiskResource.model_validate(risk) for risk in chunk.items],
                )
                for chunk in dto.chunks
            ],
        )
