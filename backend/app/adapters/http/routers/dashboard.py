"""HTTP routes for the report template (ADR-90).

The home of the platform keeps its attention inbox (ADR-79). These routes add
the part the inbox does not cover: the widgets of the report, their value,
their filters, the rows behind a number, and the layout the user keeps.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.adapters.http.deps import (
    audit_context,
    case_get_report_layout,
    case_query_report_metrics,
    case_query_widget_rows,
    case_reset_report_layout,
    case_save_report_layout,
    require_profile,
)
from app.adapters.http.responses import ApiResponse
from app.adapters.http.schemas.report import (
    ReportLayoutRequest,
    ReportLayoutResource,
    ReportMetricsRequest,
    ReportMetricsResource,
    WidgetDataRequest,
    WidgetRowsResource,
    layout_resource,
    rows_resource,
    widget_result_resource,
)
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.reports import (
    GetReportLayout,
    QueryReportMetrics,
    QueryWidgetRows,
    ResetReportLayout,
    SaveReportLayout,
)

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.post("/metrics", response_model=ApiResponse[ReportMetricsResource])
async def query_metrics(
    body: ReportMetricsRequest,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    use_case: QueryReportMetrics = Depends(case_query_report_metrics),
) -> ApiResponse[ReportMetricsResource]:
    """Return the value of every requested widget."""
    results = await use_case.execute(ctx, body.to_dtos())
    return ApiResponse.ok(
        ReportMetricsResource(widgets=[widget_result_resource(result) for result in results]),
        "Metrics calculated",
    )


@router.post("/widgets/data", response_model=ApiResponse[WidgetRowsResource])
async def query_widget_rows(
    body: WidgetDataRequest,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    use_case: QueryWidgetRows = Depends(case_query_widget_rows),
) -> ApiResponse[WidgetRowsResource]:
    """Return the rows behind the number of a widget."""
    rows = await use_case.execute(ctx, body.widget.to_dto(), body.limit, body.bucket)
    return ApiResponse.ok(rows_resource(rows), "Underlying data listed")


@router.get("/layout", response_model=ApiResponse[ReportLayoutResource])
async def get_report_layout(
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    use_case: GetReportLayout = Depends(case_get_report_layout),
) -> ApiResponse[ReportLayoutResource]:
    """Return the layout of the report of the user, or the default one."""
    layout = await use_case.execute(ctx)
    return ApiResponse.ok(layout_resource(layout), "Report layout loaded")


@router.put("/layout", response_model=ApiResponse[ReportLayoutResource])
async def save_report_layout(
    body: ReportLayoutRequest,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    use_case: SaveReportLayout = Depends(case_save_report_layout),
) -> ApiResponse[ReportLayoutResource]:
    """Store the layout of the report of the user."""
    layout = await use_case.execute(ctx, body.to_dtos())
    return ApiResponse.ok(layout_resource(layout), "Report layout saved")


@router.post("/layout/reset", response_model=ApiResponse[ReportLayoutResource])
async def reset_report_layout(
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    use_case: ResetReportLayout = Depends(case_reset_report_layout),
) -> ApiResponse[ReportLayoutResource]:
    """Restore the default layout of the report of the user."""
    layout = await use_case.execute(ctx)
    return ApiResponse.ok(layout_resource(layout), "Report layout restored")
