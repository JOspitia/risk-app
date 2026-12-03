"""Router for AI engine configuration.

Available endpoints:

- `GET /api/v1/configuration/model`: the **effective** configuration and the
  source of each value (CA-01). The `scope` parameter reads a specific scope:
  `user` or `organization`. Without it, precedence is
  `user > organization > default` (CA-04).
- `GET /api/v1/configuration/models`: the model catalog, including estimated
  VRAM. The browser requests and displays it, then compares it with device
  capacity (CA-07).
- `PUT /api/v1/configuration/model`: save configuration for a user or
  organization.

**The router does not decide permissions.** Each use case checks its own
permission (`SKILL.md` 9.1). The organization comes from the actor; the
permission grants the requested `scope` (CE-04).
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends

from app.adapters.http.deps import (
    audit_context,
    case_delete_personal_configuration,
    case_query_engine_configuration,
    case_query_model_catalog,
    case_save_engine_configuration,
    require_profile,
)
from app.adapters.http.responses import ApiResponse
from app.adapters.http.schemas.model_configuration import (
    EngineConfigurationResource,
    EngineModelResource,
    SaveEngineConfigurationRequest,
)
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.model_configuration import (
    EFFECTIVE_SCOPE,
    DeletePersonalConfiguration,
    QueryEngineConfiguration,
    QueryModelCatalog,
    SaveEngineConfiguration,
)

router = APIRouter(prefix="/api/v1/configuration", tags=["configuration"])

# The scope to read. `effective` applies precedence; the other two read that
# scope as-is, allowing the settings panel to edit the team policy without
# changing the user's personal preference.
ReadScope = Literal["effective", "user", "organization"]


@router.get("/model", response_model=ApiResponse[EngineConfigurationResource])
async def query_engine_configuration(
    scope: ReadScope = "effective",
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: QueryEngineConfiguration = Depends(case_query_engine_configuration),
) -> ApiResponse[EngineConfigurationResource]:
    """Return the effective engine configuration.

    If no configuration is saved, return defaults with `model_source = default`
    (SP-07). If both exist, personal configuration takes precedence (CA-01).
    """
    internal_scope = EFFECTIVE_SCOPE if scope == "effective" else scope
    configuration = await case.execute(internal_scope, ctx)
    return ApiResponse.ok(
        data=EngineConfigurationResource.from_model(configuration),
        message="Model configuration retrieved",
    )


@router.get("/models", response_model=ApiResponse[list[EngineModelResource]])
async def query_models(
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: QueryModelCatalog = Depends(case_query_model_catalog),
) -> ApiResponse[list[EngineModelResource]]:
    """Return the available model catalog.

    The browser requests and displays it. Models are validated **against this
    list** when saved (SP-02), and chunk size is derived from each model's
    declared context window (CA-02).
    """
    models = await case.execute(ctx)
    return ApiResponse.ok(
        data=[EngineModelResource.from_model(model) for model in models],
        message="Model catalog retrieved",
    )


@router.put("/model", response_model=ApiResponse[EngineConfigurationResource])
async def save_engine_configuration(
    cmd: SaveEngineConfigurationRequest,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: SaveEngineConfiguration = Depends(case_save_engine_configuration),
) -> ApiResponse[EngineConfigurationResource]:
    """Save engine configuration and return the effective values.

    Personal scope is the user's preference; organization scope requires
    `configuration.edit` (SP-01). Chunk size is **derived**: a value sent by
    the client is ignored (CA-02).
    """
    configuration = await case.execute(cmd.to_command(), ctx)
    return ApiResponse.ok(
        data=EngineConfigurationResource.from_model(configuration),
        message="Model configuration saved",
    )


@router.delete("/model", response_model=ApiResponse[EngineConfigurationResource])
async def delete_personal_configuration(
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
    case: DeletePersonalConfiguration = Depends(case_delete_personal_configuration),
) -> ApiResponse[EngineConfigurationResource]:
    """Delete personal configuration and return the configuration now in effect.

    Deletion is **explicit**: the organization configuration applies again, if
    one exists (CA-04, EC-06).
    """
    configuration = await case.execute(ctx)
    return ApiResponse.ok(
        data=EngineConfigurationResource.from_model(configuration),
        message="Personal configuration deleted",
    )
