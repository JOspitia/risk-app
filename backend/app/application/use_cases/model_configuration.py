"""Use cases for AI engine configuration.

Three operations:

1. **Query** the effective configuration (or a specific scope).
2. **Save** configuration for a user or organization.
3. **Query the model catalog**.

Shared rules:

1. **The permission is checked in the use case**, not the router (`SKILL.md`
   9.1), and before any query (ADR-30).
2. **Precedence is `user > organization > default`** (CA-04). The response
   includes the source of each value in `model_source` (CA-01, SP-07).
3. **The permission grants the scope, not the request body** (CE-04). The
   client requests a scope; the permission determines whether it is granted.
   Personal scope is the user's preference and does not require
   `model_configuration.edit`: that permission governs the **team policy** (HU-04
   assumption 7, SP-01).
4. **Chunk size is calculated, not written** (CA-02, CE-01). A value sent by
   the client is ignored.
5. **Nothing is saved if any value is invalid**: the model is checked against
   the catalog, ranges are validated, and chunk size is derived **before**
   writing (SP-02, SP-04, SP-05, SP-06).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final
from uuid import UUID

from app.application.audit.context import AuditContext
from app.application.dto.model_configuration import (
    EngineConfigurationDTO,
    EngineModelDTO,
    SaveEngineConfigurationCommand,
)
from app.domain.entities.audit import AuditEvent
from app.domain.entities.model_configuration import (
    ConfigurationScope,
    ConfigurationSource,
    EngineConfiguration,
    ExecutionMode,
)
from app.domain.entities.model_engine import (
    DEFAULT_MODEL,
    SUGGESTED_MODEL,
    EngineModel,
    catalog_models,
)
from app.domain.errors import (
    InvalidConfigurationError,
    InvalidExecutionModeError,
    UnauthenticatedError,
)
from app.domain.ports.audit import AuditRepository
from app.domain.ports.model_configuration import EngineConfigurationRepository
from app.domain.services.model_configuration import (
    RESERVED_TOKENS,
    TOKENS_PER_PAGE,
    calculate_pages_per_block,
    validate_context_window,
    validate_model,
    validate_overlap,
    validate_temperature,
)

# Permission to **view** the configuration. Granted to all three roles.
VIEW_CONFIGURATION_PERMISSION = "model_configuration.view"

# Permission to **edit the organization policy**. Personal scope does not require
# it (HU-04, assumption 7).
EDIT_CONFIGURATION_PERMISSION = "model_configuration.edit"

CONFIGURATION_SAVED_ACTION = "model_configuration.saved"

# Scope read when the client does not request a specific one: apply the
# `user > organization > default` precedence.
EFFECTIVE_SCOPE: Final = "effective"

# System defaults (SP-07). The default model is the strongest for structured
# extraction; a one-page overlap is the minimum that preserves data at the
# boundary between chunks.
DEFAULT_TEMPERATURE = 0.10
DEFAULT_OVERLAP = 1

# Parameters whose changes are audited (CA-10).
AUDITED_PARAMETERS = (
    "model",
    "execution_mode",
    "context_window",
    "chunk_size_pages",
    "overlap_pages",
    "temperature",
)


@dataclass(frozen=True)
class QueryEngineConfiguration:
    """The effective engine configuration and its source."""

    configuration: EngineConfigurationRepository
    allowed_models: tuple[str, ...] | None = None
    max_temperature: float = 1.0

    async def execute(self, scope: str, ctx: AuditContext) -> EngineConfigurationDTO:
        """Return configuration for the requested scope.

        `effective` applies `user > organization > default` precedence.
        `user` and `organization` read **that** scope: the settings panel
        needs them to edit team policy without changing the personal
        preference.
        """
        ctx.require(VIEW_CONFIGURATION_PERMISSION)
        user_id = _actor_user(ctx)
        organization_id = ctx.organization_id
        if organization_id is None:
            raise InvalidConfigurationError("The user does not belong to any organization")

        row, source = await _read_scope(
            self.configuration,
            scope,
            user_id,
            organization_id,
        )
        return _to_dto(row, source, self.allowed_models)


@dataclass(frozen=True)
class SaveEngineConfiguration:
    """Save engine configuration for a scope."""

    configuration: EngineConfigurationRepository
    audit: AuditRepository
    allowed_models: tuple[str, ...] | None = None
    max_temperature: float = 1.0

    async def execute(
        self,
        cmd: SaveEngineConfigurationCommand,
        ctx: AuditContext,
    ) -> EngineConfigurationDTO:
        """Save configuration and return the **effective** values.

        Run **all validations before** writing: a 422 must not leave any
        saved changes (SP-02, SP-04, SP-05, SP-06).
        """
        # The actor belongs to an organization and can view the configuration.
        # Permission to **edit the team policy** is checked below, only for that
        # scope (SP-01, CE-04).
        ctx.require(VIEW_CONFIGURATION_PERMISSION)
        user_id = _actor_user(ctx)
        actor_organization = ctx.organization_id
        if actor_organization is None:
            raise InvalidConfigurationError("The user does not belong to any organization")

        scope = _scope_from(cmd.scope)

        # 1. The permission grants the scope (CE-04, SP-01). Personal scope is
        #    the user's own preference and does not require `model_configuration.edit`.
        if scope is ConfigurationScope.ORGANIZATION:
            ctx.require(EDIT_CONFIGURATION_PERMISSION)
            organization_id = actor_organization
        else:
            organization_id = None

        # 2. Validate the model against the current catalog (SP-02, SP-08).
        catalog = catalog_models(self.allowed_models)
        model = validate_model(cmd.model, catalog)

        # 3. Execution mode: only the browser is supported in v1 (CA-11, CE-08).
        mode = _mode_from(cmd.execution_mode)

        # 4. The context window belongs to the model (SP-06, EC-02).
        window = cmd.context_window if cmd.context_window is not None else model.context_window
        window = validate_context_window(window, model)

        # 5. Temperature (SP-04, EC-03, EC-06).
        temperature = validate_temperature(cmd.temperature, self.max_temperature)

        # 6. Chunk size is DERIVED (CA-02, CE-01). Ignore the client value:
        #    the stored value is calculated from the context window.
        chunk_size_pages = calculate_pages_per_block(
            window,
            RESERVED_TOKENS,
            TOKENS_PER_PAGE,
        )

        # 7. Validate overlap against the derived chunk size (SP-05, EC-07).
        overlap = validate_overlap(cmd.overlap_pages, chunk_size_pages)

        # 8. Persist the configuration. `user_id` must come from the actor,
        #    never from the request body (CE-05).
        row = EngineConfiguration(
            user_id=user_id if scope is ConfigurationScope.USER else None,
            organization_id=organization_id,
            scope=scope,
            model=model.key,
            execution_mode=mode,
            chunk_size_pages=chunk_size_pages,
            overlap_pages=overlap,
            context_window=window,
            temperature=temperature,
        )

        # 9. Read the previous value for the audit log (CA-10).
        previous = await self._read_previous(scope, user_id, organization_id)

        await self.configuration.save(row)
        await self._record(previous, row, ctx)

        # 10. Read the effective configuration after the change.
        effective, source = await _read_scope(
            self.configuration,
            EFFECTIVE_SCOPE,
            user_id,
            actor_organization,
        )
        return _to_dto(effective, source, self.allowed_models)

    async def _read_previous(
        self,
        scope: ConfigurationScope,
        user_id: UUID,
        organization_id: UUID | None,
    ) -> EngineConfiguration | None:
        """Return the row to be replaced, if one exists."""
        if scope is ConfigurationScope.USER:
            return await self.configuration.get_by_user(user_id)
        if organization_id is None:
            return None
        return await self.configuration.get_by_organization(organization_id)

    async def _record(
        self,
        previous: EngineConfiguration | None,
        new: EngineConfiguration,
        ctx: AuditContext,
    ) -> None:
        """Record the change in the audit log (CA-10).

        The entry records **which parameter** changed, **its previous value**,
        **its new value**, and the actor. The scope change is also audited
        because it determines who is affected by the next analysis.
        """
        await self.audit.record(
            AuditEvent(
                actor=ctx.name or str(ctx.user_id),
                action=CONFIGURATION_SAVED_ACTION,
                entity="engine_configuration",
                user_id=ctx.user_id,
                organization_id=ctx.organization_id,
                details={
                    "scope": new.scope.value,
                    "parameters": _changes(previous, new),
                },
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )


@dataclass(frozen=True)
class DeletePersonalConfiguration:
    """Delete the actor's personal configuration."""

    configuration: EngineConfigurationRepository
    allowed_models: tuple[str, ...] | None = None

    async def execute(self, ctx: AuditContext) -> EngineConfigurationDTO:
        """Delete personal configuration and return the effective values.

        Deletion is **explicit**, not a silent fallback: after deletion, the
        organization configuration applies again (CA-04, EC-06).
        """
        ctx.require(VIEW_CONFIGURATION_PERMISSION)
        user_id = _actor_user(ctx)
        organization_id = ctx.organization_id
        if organization_id is None:
            raise InvalidConfigurationError("The user does not belong to any organization")

        await self.configuration.delete_personal()

        effective, source = await _read_scope(
            self.configuration,
            EFFECTIVE_SCOPE,
            user_id,
            organization_id,
        )
        return _to_dto(effective, source, self.allowed_models)


@dataclass(frozen=True)
class QueryModelCatalog:
    """Return the model catalog available to the browser."""

    allowed_models: tuple[str, ...] | None = None

    async def execute(self, ctx: AuditContext) -> list[EngineModelDTO]:
        """Return models in the current catalog.

        No database is needed: the catalog lives in the backend, which
        validates models and calculates values (SP-02, CA-02); the browser
        requests and displays it.
        """
        ctx.require(VIEW_CONFIGURATION_PERMISSION)
        return [
            EngineModelDTO(
                key=model.key,
                name=model.name,
                context_window=model.context_window,
                estimated_vram_mb=model.estimated_vram_mb,
                requires_shader_f16=model.requires_shader_f16,
                thinking_mode=model.thinking_mode,
                recommended_for_extraction=model.recommended_for_extraction,
                note=model.note,
                provider=model.provider,
                status=model.status,
            )
            for model in catalog_models(self.allowed_models)
        ]


async def _read_scope(
    configuration: EngineConfigurationRepository,
    scope: str,
    user_id: UUID,
    organization_id: UUID,
) -> tuple[EngineConfiguration | None, ConfigurationSource]:
    """Return the requested scope's row and its source.

    Precedence is `user > organization > default` (CA-04): first the
    personal configuration, then the organization configuration, and finally
    system defaults with `model_source = default` (SP-07).
    """
    if scope == ConfigurationScope.USER.value:
        row = await configuration.get_by_user(user_id)
        source = ConfigurationSource.USER if row is not None else ConfigurationSource.DEFAULT
        return row, source

    if scope == ConfigurationScope.ORGANIZATION.value:
        row = await configuration.get_by_organization(organization_id)
        source = (
            ConfigurationSource.ORGANIZATION if row is not None else ConfigurationSource.DEFAULT
        )
        return row, source

    row = await configuration.get_by_user(user_id)
    if row is not None:
        return row, ConfigurationSource.USER

    row = await configuration.get_by_organization(organization_id)
    if row is not None:
        return row, ConfigurationSource.ORGANIZATION

    return None, ConfigurationSource.DEFAULT


def _to_dto(
    row: EngineConfiguration | None,
    source: ConfigurationSource,
    allowed_models: tuple[str, ...] | None,
) -> EngineConfigurationDTO:
    """Map the row (or default values) to the response DTO."""
    catalog = catalog_models(allowed_models)

    if row is None:
        default_model_row = _default_model(catalog)
        return EngineConfigurationDTO(
            model=default_model_row.key,
            model_source=source.value,
            execution_mode=ExecutionMode.LOCAL_BROWSER.value,
            context_window=default_model_row.context_window,
            chunk_size_pages=calculate_pages_per_block(
                default_model_row.context_window,
                RESERVED_TOKENS,
                TOKENS_PER_PAGE,
            ),
            chunk_size_pages_derived=True,
            overlap_pages=DEFAULT_OVERLAP,
            temperature=DEFAULT_TEMPERATURE,
            model_available=True,
            suggested_model=SUGGESTED_MODEL,
            can_use_suggested=_is_in_catalog(SUGGESTED_MODEL, catalog),
        )

    return EngineConfigurationDTO(
        model=row.model,
        model_source=source.value,
        execution_mode=row.execution_mode.value,
        context_window=row.context_window,
        chunk_size_pages=row.chunk_size_pages,
        chunk_size_pages_derived=True,
        overlap_pages=row.overlap_pages,
        temperature=row.temperature,
        # A model removed from the catalog remains **valid for reading**: mark
        # it `unavailable` and reject it only when saving (SP-08).
        model_available=_is_in_catalog(row.model, catalog),
        suggested_model=SUGGESTED_MODEL,
        can_use_suggested=_is_in_catalog(SUGGESTED_MODEL, catalog),
    )


def _default_model(catalog: tuple[EngineModel, ...]) -> EngineModel:
    """Return the default model, or the first catalog model if it is absent.

    Filtering `AVAILABLE_MODELS` may exclude the default model. In that
    case, use the first model in the current catalog so the response never
    points to a model that cannot be saved.
    """
    for model in catalog:
        if model.key == DEFAULT_MODEL:
            return model
    if catalog:
        return catalog[0]
    raise InvalidConfigurationError("The model catalog is empty: there is no model to apply")


def _is_in_catalog(key: str, catalog: tuple[EngineModel, ...]) -> bool:
    """Return whether the model is still available in the current catalog."""
    return any(model.key == key for model in catalog)


def _changes(
    previous: EngineConfiguration | None,
    new: EngineConfiguration,
) -> list[dict[str, object]]:
    """Return changed parameters with their previous and new values.

    The audit log must answer: "which parameter, previous value, new value,
    and who changed it" (CA-10).
    """
    changes: list[dict[str, object]] = []
    for parameter in AUDITED_PARAMETERS:
        new_value = getattr(new, parameter)
        previous_value = getattr(previous, parameter) if previous is not None else None
        if previous is not None and previous_value == new_value:
            continue
        changes.append(
            {
                "parameter": parameter,
                "previous_value": _text(previous_value),
                "new_value": _text(new_value),
            }
        )
    return changes


def _text(value: object) -> object:
    """Return a parameter value in the format stored in the audit log."""
    if isinstance(value, ExecutionMode):
        return value.value
    return value


def _actor_user(ctx: AuditContext) -> UUID:
    """Return the actor's ID.

    Configuration **always** belongs to the actor; the request body cannot
    change that (CE-05).
    """
    if ctx.user_id is None:
        raise UnauthenticatedError()
    return ctx.user_id


def _scope_from(value: str) -> ConfigurationScope:
    """Return the requested scope, or 422 if it is neither supported value."""
    try:
        return ConfigurationScope(value)
    except ValueError as exc:
        raise InvalidConfigurationError(
            f"The scope '{value}' does not exist: it must be 'user' or 'organization'"
        ) from exc


def _mode_from(value: str) -> ExecutionMode:
    """Return the execution mode, or 422 if it does not exist (CA-11, CE-08).

    In v1, the engine runs in the user's browser: there is no model server, so
    `python_server` does not describe a real mode.
    """
    try:
        return ExecutionMode(value)
    except ValueError as exc:
        raise InvalidExecutionModeError(execution_mode=value) from exc
