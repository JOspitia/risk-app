"""List, create, and explicitly replace personal risk filter preferences."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.adapters.http.deps import audit_context, require_profile, saved_risk_views_case
from app.adapters.http.responses import ApiResponse, PaginatedApiResponse
from app.adapters.http.schemas.saved_risk_views import (
    SavedRiskViewResource,
    WriteSavedRiskViewRequest,
)
from app.application.audit.context import AuditContext
from app.application.use_cases.saved_risk_views import SavedRiskViews

router = APIRouter(
    prefix="/api/v1/risks/saved-views", tags=["risks"], dependencies=[Depends(require_profile)]
)


Context = Annotated[AuditContext, Depends(audit_context)]
Case = Annotated[SavedRiskViews, Depends(saved_risk_views_case)]


@router.get("", response_model=PaginatedApiResponse[list[SavedRiskViewResource]])
async def list_saved_risk_views(
    ctx: Context,
    case: Case,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedApiResponse[list[SavedRiskViewResource]]:
    """List the actor's saved views in their current organization."""
    views, total = await case.list(ctx, page, size)
    return PaginatedApiResponse.ok_paginated(
        [SavedRiskViewResource.from_view(view) for view in views], page, size, total
    )


@router.post(
    "", status_code=status.HTTP_201_CREATED, response_model=ApiResponse[SavedRiskViewResource]
)
async def create_saved_risk_view(
    body: WriteSavedRiskViewRequest, ctx: Context, case: Case
) -> ApiResponse[SavedRiskViewResource]:
    """Create a new named view without changing any existing view."""
    view = await case.create(ctx, body.name, body.filters.to_criteria())
    return ApiResponse.ok(SavedRiskViewResource.from_view(view))


@router.put("/{view_id}", response_model=ApiResponse[SavedRiskViewResource])
async def update_saved_risk_view(
    view_id: UUID, body: WriteSavedRiskViewRequest, ctx: Context, case: Case
) -> ApiResponse[SavedRiskViewResource]:
    """Replace one existing view's name and filters without changing its identity."""
    view = await case.update(ctx, view_id, body.name, body.filters.to_criteria())
    return ApiResponse.ok(SavedRiskViewResource.from_view(view))
