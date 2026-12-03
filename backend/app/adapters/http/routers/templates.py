"""HTTP routes for extraction templates."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.adapters.http.deps import (
    audit_context,
    case_activate_template_version,
    case_create_template,
    case_deactivate_template_version,
    case_edit_template,
    case_get_template,
    case_list_template_filter_options,
    case_list_templates,
    case_query_active_template,
    require_profile,
)
from app.adapters.http.responses import ApiResponse
from app.adapters.http.schemas.templates import (
    ActiveTemplateResource,
    CreateTemplateRequest,
    EditTemplateRequest,
    TemplateDetailResource,
    TemplateFilterOptionResource,
    TemplateResource,
)
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.dto.templates import ChangeTemplateVersionCommand
from app.application.use_cases.templates import (
    ActivateTemplateVersion,
    CreateTemplate,
    DeactivateTemplateVersion,
    EditTemplate,
    GetTemplate,
    ListTemplateFilterOptions,
    ListTemplates,
    QueryActiveTemplate,
)

router = APIRouter(prefix="/api/v1/templates", tags=["templates"])


@router.get(
    "/active",
    response_model=ApiResponse[ActiveTemplateResource],
)
async def query_active_template(
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: QueryActiveTemplate = Depends(case_query_active_template),
) -> ApiResponse[ActiveTemplateResource]:
    """Return the organization's active template.

    It is the one the browser uses to build the prompt and the JSON Schema:
    without it, the client cannot invent the schema (SP-08).

    And 422 when the organization has a template but **no active version**:
    the organization's template blocks the system one (HU-11, S10).
    """
    result = await case.execute(ctx)
    return ApiResponse.ok(
        ActiveTemplateResource.from_dto(result),
        message="Active template",
    )


@router.get(
    "",
    response_model=ApiResponse[list[TemplateResource]],
)
async def list_templates(
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: ListTemplates = Depends(case_list_templates),
) -> ApiResponse[list[TemplateResource]]:
    """List visible organization and system templates.

    Each one states its version, whether it is active, and which organization
    it belongs to (EC-02).
    """
    result = await case.execute(ctx)
    return ApiResponse.ok(
        [TemplateResource.from_dto(template) for template in result],
        message="Templates",
    )


@router.post(
    "",
    response_model=ApiResponse[TemplateResource],
    status_code=status.HTTP_201_CREATED,
)
async def create_template(
    cmd: CreateTemplateRequest,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: CreateTemplate = Depends(case_create_template),
) -> ApiResponse[TemplateResource]:
    """Create a template as active version 1.

    The name is unique per organization: if one already exists with that name,
    the response is 409 (SP-09).
    """
    result = await case.execute(cmd.to_command(), ctx)
    return ApiResponse.ok(
        TemplateResource.from_dto(result),
        message="Template created",
    )


@router.get(
    "/filter-options",
    response_model=ApiResponse[list[TemplateFilterOptionResource]],
)
async def list_template_filter_options(
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: ListTemplateFilterOptions = Depends(case_list_template_filter_options),
) -> ApiResponse[list[TemplateFilterOptionResource]]:
    """List visible template versions for document and history filters."""
    result = await case.execute(ctx)
    return ApiResponse.ok(
        [TemplateFilterOptionResource.from_dto(option) for option in result],
        message="Template filter options",
    )


@router.get(
    "/{template_id}",
    response_model=ApiResponse[TemplateDetailResource],
)
async def get_template(
    template_id: UUID,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: GetTemplate = Depends(case_get_template),
) -> ApiResponse[TemplateDetailResource]:
    """Return template details, including versions and analysis counts.

    Versions go from newest to oldest (HU-11, 7.1).
    """
    result = await case.execute(template_id, ctx)
    return ApiResponse.ok(
        TemplateDetailResource.from_dto(result),
        message="Template",
    )


@router.put(
    "/{template_id}",
    response_model=ApiResponse[TemplateResource],
)
async def edit_template(
    template_id: UUID,
    cmd: EditTemplateRequest,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: EditTemplate = Depends(case_edit_template),
) -> ApiResponse[TemplateResource]:
    """Edit a template by creating a new version.

    The previous version stays **intact**: the analyses that used it keep
    pointing to it (CA-01). The system template cannot be edited from the
    interface: it is 403 (SP-07).
    """
    result = await case.execute(cmd.to_command(), template_id, ctx)
    return ApiResponse.ok(
        TemplateResource.from_dto(result),
        message="Template updated",
    )


@router.put(
    "/{template_id}/versions/{version}/activate",
    response_model=ApiResponse[TemplateResource],
)
async def activate_template_version(
    template_id: UUID,
    version: int,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: ActivateTemplateVersion = Depends(case_activate_template_version),
) -> ApiResponse[TemplateResource]:
    """Activate a version, deactivating the current one.

    It is a single atomic operation, and the unique index guarantees that two
    versions cannot remain active (CA-03).
    """
    result = await case.execute(
        ChangeTemplateVersionCommand(
            template_id=template_id,
            version=version,
            activate=True,
        ),
        ctx,
    )
    return ApiResponse.ok(
        TemplateResource.from_dto(result),
        message="Version activated",
    )


@router.put(
    "/{template_id}/versions/{version}/deactivate",
    response_model=ApiResponse[TemplateResource],
)
async def deactivate_template_version(
    template_id: UUID,
    version: int,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: DeactivateTemplateVersion = Depends(case_deactivate_template_version),
) -> ApiResponse[TemplateResource]:
    """Deactivate a template version.

    Leaving the template with no active version is allowed: new analyses fail
    with an explicit 422, not with a generic error (EC-06, SP-12).
    """
    result = await case.execute(
        ChangeTemplateVersionCommand(
            template_id=template_id,
            version=version,
            activate=False,
        ),
        ctx,
    )
    return ApiResponse.ok(
        TemplateResource.from_dto(result),
        message="Version deactivated",
    )
