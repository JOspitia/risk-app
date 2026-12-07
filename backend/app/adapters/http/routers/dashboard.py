"""HTTP routes for the interactive metrics workspace (ADR-88).

The home of the platform keeps its attention inbox (ADR-79). These routes add
the part the inbox does not cover: the widgets the user arranges, their value,
and the layout they keep per user.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.adapters.http.deps import (
    audit_context,
    case_get_dashboard_layout,
    case_query_risk_metrics,
    case_reset_dashboard_layout,
    case_save_dashboard_layout,
    require_profile,
)
from app.adapters.http.responses import ApiResponse
from app.adapters.http.schemas.risks import (
    DashboardLayoutRequest,
    DashboardLayoutResource,
    MetricsRequest,
    MetricsResource,
    layout_resource,
    metric_result_resource,
)
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.risks import (
    GetDashboardLayout,
    QueryRiskMetrics,
    ResetDashboardLayout,
    SaveDashboardLayout,
)

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.post("/metrics", response_model=ApiResponse[MetricsResource])
async def query_metrics(
    body: MetricsRequest,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    use_case: QueryRiskMetrics = Depends(case_query_risk_metrics),
) -> ApiResponse[MetricsResource]:
    """Return the value of every requested widget."""
    results = await use_case.execute(ctx, body.to_dtos())
    return ApiResponse.ok(
        MetricsResource(widgets=[metric_result_resource(result) for result in results]),
        "Metrics calculated",
    )


@router.get("/layout", response_model=ApiResponse[DashboardLayoutResource])
async def get_dashboard_layout(
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    use_case: GetDashboardLayout = Depends(case_get_dashboard_layout),
) -> ApiResponse[DashboardLayoutResource]:
    """Return the layout of the home of the user, or the default one."""
    layout = await use_case.execute(ctx)
    return ApiResponse.ok(layout_resource(layout), "Dashboard layout loaded")


@router.put("/layout", response_model=ApiResponse[DashboardLayoutResource])
async def save_dashboard_layout(
    body: DashboardLayoutRequest,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    use_case: SaveDashboardLayout = Depends(case_save_dashboard_layout),
) -> ApiResponse[DashboardLayoutResource]:
    """Store the layout of the home of the user."""
    layout = await use_case.execute(ctx, body.to_dtos())
    return ApiResponse.ok(layout_resource(layout), "Dashboard layout saved")


@router.post("/layout/reset", response_model=ApiResponse[DashboardLayoutResource])
async def reset_dashboard_layout(
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    use_case: ResetDashboardLayout = Depends(case_reset_dashboard_layout),
) -> ApiResponse[DashboardLayoutResource]:
    """Restore the default layout of the home of the user."""
    layout = await use_case.execute(ctx)
    return ApiResponse.ok(layout_resource(layout), "Dashboard layout restored")
