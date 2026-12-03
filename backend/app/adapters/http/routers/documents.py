"""HTTP routes for direct upload, confirmation, download, and analysis."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.adapters.http.deps import (
    audit_context,
    case_confirm_file,
    case_delete_document,
    case_download_file,
    case_get_analysis,
    case_get_blocks,
    case_get_document,
    case_list_documents,
    case_register_analysis,
    case_register_document,
    case_verify_document_retry,
    require_profile,
)
from app.adapters.http.responses import ApiResponse, PaginatedApiResponse
from app.adapters.http.schemas.documents import (
    AnalysisResource,
    ConfirmedFileResource,
    DocumentBlocksResource,
    DocumentDetailResource,
    DocumentDownloadResource,
    DocumentPageResource,
    RegisterAnalysisRequest,
    RegisterDocumentRequest,
    RegisteredAnalysisResource,
    RegisteredDocumentResource,
    VerifyRetryRequest,
    VerifyRetryResource,
)
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.documents import (
    ConfirmDocumentFile,
    DeleteDocument,
    DownloadDocumentFile,
    GetDocumentAnalysis,
    GetDocumentBlocks,
    GetDocumentDetail,
    ListDocuments,
    ListingFilters,
    RegisterAnalysis,
    RegisterDocument,
    VerifyDocumentRetry,
)

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


@router.delete("/{document_id}", response_model=ApiResponse[None])
async def delete_document(
    document_id: UUID,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: DeleteDocument = Depends(case_delete_document),
) -> ApiResponse[None]:
    await case.execute(document_id, ctx)
    return ApiResponse.ok(None, message="Document and file deleted")


@router.post(
    "",
    response_model=ApiResponse[RegisteredDocumentResource],
    status_code=status.HTTP_201_CREATED,
)
async def register_document(
    cmd: RegisterDocumentRequest,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: RegisterDocument = Depends(case_register_document),
) -> ApiResponse[RegisteredDocumentResource]:
    result = await case.execute(cmd.to_command(), ctx)
    return ApiResponse.ok(
        RegisteredDocumentResource.from_dto(result),
        message="Document registered. Upload the file to archive it.",
    )


@router.post(
    "/{document_id}/verify-retry",
    response_model=ApiResponse[VerifyRetryResource],
)
async def verify_document_retry(
    document_id: UUID,
    cmd: VerifyRetryRequest,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: VerifyDocumentRetry = Depends(case_verify_document_retry),
) -> ApiResponse[VerifyRetryResource]:
    result = await case.execute(
        document_id,
        cmd.file_name,
        cmd.sha256,
        cmd.total_pages,
        cmd.size_bytes,
        cmd.mime_type,
        ctx,
    )
    return ApiResponse.ok(
        VerifyRetryResource.from_dto(result),
        message="Pending document metadata updated for retry",
    )


@router.post(
    "/{document_id}/file",
    response_model=ApiResponse[ConfirmedFileResource],
)
async def confirm_file(
    document_id: UUID,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: ConfirmDocumentFile = Depends(case_confirm_file),
) -> ApiResponse[ConfirmedFileResource]:
    result = await case.execute(document_id, ctx)
    return ApiResponse.ok(
        ConfirmedFileResource.from_dto(result),
        message="File archived successfully",
    )


@router.get(
    "/{document_id}/download",
    response_model=ApiResponse[DocumentDownloadResource],
)
async def download_file(
    document_id: UUID,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: DownloadDocumentFile = Depends(case_download_file),
) -> ApiResponse[DocumentDownloadResource]:
    result = await case.execute(document_id, ctx)
    return ApiResponse.ok(
        DocumentDownloadResource.from_dto(result),
        message="Download link generated",
    )


@router.get(
    "",
    response_model=PaginatedApiResponse[DocumentPageResource],
)
async def list_documents(
    page: int = Query(1, description="List page. Values are clamped, not rejected."),
    size: int = Query(20, description="Documents per page. Values are clamped to 100."),
    document_status: str = Query(
        "all",
        alias="status",
        description="in_progress | completed | error | interrupted | all",
    ),
    document_scope: str = Query(
        "organization",
        alias="scope",
        description="my_documents | organization",
    ),
    template_id: UUID | None = Query(None),
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: ListDocuments = Depends(case_list_documents),
) -> PaginatedApiResponse[DocumentPageResource]:
    """List documents visible to the requester.

    Scope is permission-controlled: requesting `organization` without
    `analyses.view_all` returns the requester's own list, not an error (SP-04).
    """
    result = await case.execute(
        ListingFilters(
            page=page,
            size=size,
            status=document_status,
            scope=document_scope,
            template_id=template_id,
        ),
        ctx,
    )
    return PaginatedApiResponse.ok_paginated(
        DocumentPageResource.from_dto(result),
        page=result.page,
        size=result.size,
        total=result.total,
        message="Documents listed",
    )


@router.get(
    "/{document_id}",
    response_model=ApiResponse[DocumentDetailResource],
)
async def get_document(
    document_id: UUID,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: GetDocumentDetail = Depends(case_get_document),
) -> ApiResponse[DocumentDetailResource]:
    """Return a document's details, status, and progress."""
    result = await case.execute(document_id, ctx)
    return ApiResponse.ok(
        DocumentDetailResource.from_dto(result),
        message="Document retrieved",
    )


@router.get(
    "/{document_id}/analysis",
    response_model=ApiResponse[AnalysisResource],
)
async def get_analysis(
    document_id: UUID,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: GetDocumentAnalysis = Depends(case_get_analysis),
) -> ApiResponse[AnalysisResource]:
    """Return the document analysis mapped through its DTO.

    If the document has no analysis yet, return 404, never an empty analysis
    (SP-11 and SP-12).
    """
    result = await case.execute(document_id, ctx)
    return ApiResponse.ok(
        AnalysisResource.from_dto(result),
        message="Analysis retrieved",
    )


@router.get(
    "/{document_id}/chunks",
    response_model=PaginatedApiResponse[DocumentBlocksResource],
)
async def get_blocks(
    document_id: UUID,
    page: int = Query(1, description="Block page. Values are clamped"),
    size: int = Query(20, description="Blocks per page. Values are clamped to 100"),
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: GetDocumentBlocks = Depends(case_get_blocks),
) -> PaginatedApiResponse[DocumentBlocksResource]:
    """Return document blocks and the page each item came from."""
    result = await case.execute(document_id, page, size, ctx)
    return PaginatedApiResponse.ok_paginated(
        DocumentBlocksResource.from_dto(result),
        page=result.page,
        size=result.size,
        total=result.total,
        message="Document blocks retrieved",
    )


@router.post(
    "/{document_id}/analysis",
    response_model=ApiResponse[RegisteredAnalysisResource],
    status_code=status.HTTP_201_CREATED,
)
async def register_analysis(
    document_id: UUID,
    cmd: RegisterAnalysisRequest,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: RegisterAnalysis = Depends(case_register_analysis),
) -> ApiResponse[RegisteredAnalysisResource]:
    """Register the analysis result produced by the browser.

    The backend revalidates **everything** against the active template before
    persistence, and saves it in a single transaction (HU-07, 7.5).
    """
    result = await case.execute(cmd.to_command(document_id), ctx)
    return ApiResponse.ok(
        RegisteredAnalysisResource.from_dto(result),
        message="Analysis saved",
    )
