"""HTTP routes for reanalysis with the active template (HU-10, T3).

Three routes, all scoped to the actor's document:

- `POST /{id}/reanalyze`: opens the reanalysis job.
- `GET /{id}/reanalyze`: reports whether reanalysis is available and why not (CA-04).
- `GET /{id}/comparison`: compares risks (CA-12).

The router **makes no decisions**: it calls the use case and maps the DTO to
the resource. The use case checks the permission (`SKILL.md` 9.1).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.adapters.http.deps import (
    audit_context,
    case_compare_analyses,
    case_open_reanalysis,
    case_query_reanalysis_status,
    require_profile,
)
from app.adapters.http.responses import ApiResponse, timestamp
from app.adapters.http.schemas.reanalysis import (
    ComparisonResource,
    ReanalysisResource,
    ReanalysisStatusResource,
)
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.reanalysis import (
    CompareDocumentAnalyses,
    OpenReanalysis,
    QueryReanalysisStatus,
)

router = APIRouter(prefix="/api/v1/documents", tags=["reanalysis"])


@router.post(
    "/{document_id}/reanalyze",
    response_model=ApiResponse[ReanalysisResource],
    status_code=status.HTTP_201_CREATED,
)
async def open_reanalysis(
    document_id: UUID,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: OpenReanalysis = Depends(case_open_reanalysis),
) -> ApiResponse[ReanalysisResource]:
    """Request reanalysis of the document with the active template.

    The file is not sent: the browser downloads the PDF from the private
    bucket (CA-01). This route only opens the job (CA-03).
    """
    result = await case.execute(document_id, ctx)
    return ApiResponse.ok(
        ReanalysisResource.from_dto(result),
        message="Reanalysis requested",
    )


@router.get(
    "/{document_id}/reanalyze",
    response_model=ApiResponse[ReanalysisStatusResource],
)
async def query_reanalysis_status(
    document_id: UUID,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: QueryReanalysisStatus = Depends(case_query_reanalysis_status),
) -> ApiResponse[ReanalysisStatusResource]:
    """Report whether the document can be reanalyzed, and why not.

    The UI checks this endpoint before **offering** the action: if the
    template has not changed, the action is not offered (CA-04).
    """
    result = await case.execute(document_id, ctx)
    return ApiResponse.ok(
        ReanalysisStatusResource.from_dto(result),
        message="Reanalysis status retrieved",
    )


@router.get(
    "/{document_id}/comparison",
    response_model=ApiResponse[ComparisonResource],
)
async def compare_analyses(
    document_id: UUID,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: CompareDocumentAnalyses = Depends(case_compare_analyses),
) -> ApiResponse[ComparisonResource]:
    """Compare the current analysis with the previous one.

    If the document has no previous analysis to compare with, there is
    nothing to return: the response has a null `data` field.
    """
    result = await case.execute(document_id, ctx)
    if result is None:
        return ApiResponse[ComparisonResource](
            success=True,
            message="The document has no previous analysis to compare with",
            data=None,
            errors=None,
            timestamp=timestamp(),
        )
    return ApiResponse.ok(
        ComparisonResource.from_dto(result),
        message="Comparison retrieved",
    )
