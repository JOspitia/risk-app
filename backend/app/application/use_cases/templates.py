"""Use cases for extraction templates (HU-11).

Shared rules:

1. **The use case checks the permission**, not the router
   (`SKILL.md` 9.1), and **before** querying the row (ADR-30): if permission
   is missing, the response is 403 without any query.
2. **The organization comes from the actor's context**, never from the
   request body (CE-04).
3. **The server assigns the version and `active` state**: client-provided
   values are ignored (CE-01, CE-02).
4. **Editing creates a version instead of modifying one** (ADR-34, S2). The
   previous row remains unchanged with its `version` (CA-01).
5. **Invalid data is never saved**: the schema is validated against the
   subset supported by the engine and the instruction length is limited,
   **before** writing (SP-03, SP-04, SP-05).

**Which template is active.** The organization template takes precedence. If
the organization has none, the **system template** (the one with a null
`organization_id`) is used as a fallback for organizations that have not
defined their own. If neither exists, there is no active template.

**An organization template takes precedence over the system template**
(HU-11, S10): if the organization has a template but none of its versions is
active, analysis fails with **422** and does **not** silently fall back to the
system template. Deactivation is valid (SP-12, EC-06); the subsequent analysis
fails with an explicit error.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.application.audit.context import AuditContext
from app.application.dto.templates import (
    ChangeTemplateVersionCommand,
    CreateTemplateCommand,
    EditTemplateCommand,
    TemplateDetailDTO,
    TemplateFilterOptionDTO,
    TemplateResourceDTO,
    TemplateVersionDTO,
)
from app.domain.entities.audit import AuditEvent
from app.domain.errors import (
    ActiveTemplateNotFoundError,
    DuplicateTemplateError,
    ForbiddenError,
    InvalidOperationError,
    NotFoundError,
    TemplateWithoutActiveVersionError,
)
from app.domain.ports.audit import AuditRepository
from app.domain.ports.templates import ExtractionTemplate, TemplateRepository
from app.domain.services.template_schema_validation import (
    validate_template_instruction,
    validate_template_schema,
)

# Permission to **view** available templates. Granted to all three roles.
VIEW_TEMPLATES_PERMISSION = "templates.view"

# Permission to **edit** templates: create, version, activate, and deactivate.
# Granted to **admins only** (the matrix is stored as data).
EDIT_TEMPLATES_PERMISSION = "templates.edit"

# Audit-log actions. The pattern is `entity.verb` (HU-11).
TEMPLATE_CREATED_ACTION = "template.created"
TEMPLATE_VERSION_CREATED_ACTION = "template.version_created"
TEMPLATE_ACTIVATED_ACTION = "template.activated"
TEMPLATE_DEACTIVATED_ACTION = "template.deactivated"

# Entity recorded in the audit log.
TEMPLATE_ENTITY = "template"


@dataclass(frozen=True)
class ActiveTemplateDTO:
    """Template used by the browser to build the prompt and schema."""

    template_id: UUID
    version: int
    instruction: str
    schema: dict[str, Any]


@dataclass(frozen=True)
class QueryActiveTemplate:
    """Active template for the actor's organization."""

    templates: TemplateRepository

    async def execute(self, ctx: AuditContext) -> ActiveTemplateDTO:
        """Return the active template, or 404 if the organization has none.

        Return 422 if it has a template but **none of its versions is active**:
        the error is explicit instead of silently falling back to the system
        template (HU-11, S10).
        """
        ctx.require(VIEW_TEMPLATES_PERMISSION)
        organization_id = ctx.organization_id
        if organization_id is None:  # pragma: no cover - `ctx.require` already prevents it
            raise ActiveTemplateNotFoundError()

        visible_rows = await self.templates.list_visible()
        candidate = choose_active_template(visible_rows, organization_id)
        if candidate is None:
            # Visible templates exist, but none has an active version: the
            # organization template takes precedence over the system template,
            # so analysis cannot continue (S10, SP-11, EC-06).
            if visible_rows:
                raise TemplateWithoutActiveVersionError()
            raise ActiveTemplateNotFoundError()

        return ActiveTemplateDTO(
            template_id=candidate.id,
            version=candidate.version,
            instruction=candidate.instruction,
            schema=candidate.schema,
        )


@dataclass(frozen=True)
class ListTemplates:
    """Templates visible to the actor's organization."""

    templates: TemplateRepository

    async def execute(self, ctx: AuditContext) -> list[TemplateResourceDTO]:
        """Return one entry per template, including its version and active state.

        Visible templates include those belonging to the actor's organization
        and system templates. Each entry identifies its organization so the
        interface can distinguish them (CE-02) and prioritize the organization
        template in the selector.
        """
        ctx.require(VIEW_TEMPLATES_PERMISSION)
        visible_rows = await self.templates.list_visible()
        return [_to_resource(template) for template in _by_identity(visible_rows)]


@dataclass(frozen=True)
class ListTemplateFilterOptions:
    """Visible versions used to filter documents by their analyses."""

    templates: TemplateRepository

    async def execute(self, ctx: AuditContext) -> list[TemplateFilterOptionDTO]:
        ctx.require(VIEW_TEMPLATES_PERMISSION)
        visible_rows = await self.templates.list_visible()
        counts = await self.templates.count_analyses([row.id for row in visible_rows])
        sorted_rows = sorted(visible_rows, key=lambda row: (row.name, row.version))
        options = [
            TemplateFilterOptionDTO(
                template_id=row.id,
                name=row.name,
                version=row.version,
                active=row.active,
                is_system=row.organization_id is None,
                analysis=counts[row.id],
            )
            for row in sorted_rows
            if counts.get(row.id, 0) > 0
        ]
        return options


@dataclass(frozen=True)
class GetTemplate:
    """Template details, including its version history."""

    templates: TemplateRepository

    async def execute(self, template_id: UUID, ctx: AuditContext) -> TemplateDetailDTO:
        """Return the template and its versions, newest first.

        Each version reports **how many analyses used it**: deactivation does
        not delete analyses, and the history provides the evidence (CA-07, S11).

        Return 404 if the template does not exist or is not visible (SP-06,
        SP-08). The response does not confirm whether that identifier exists
        in another organization.
        """
        ctx.require(VIEW_TEMPLATES_PERMISSION)
        visible_rows = await self.templates.list_visible()
        template = _by_id(visible_rows, template_id)
        if template is None:
            raise NotFoundError("The template does not exist")

        versions = sorted(
            _versions_of(visible_rows, template),
            key=lambda version: version.version,
            reverse=True,
        )
        counts = await self.templates.count_analyses([version.id for version in versions])
        current = _chosen(versions)

        return TemplateDetailDTO(
            template_id=current.id,
            name=current.name,
            version=current.version,
            active=current.active,
            organization_id=current.organization_id,
            is_system=current.organization_id is None,
            versions=[
                TemplateVersionDTO(
                    version=version.version,
                    active=version.active,
                    instruction=version.instruction,
                    schema=version.schema,
                    analysis=counts.get(version.id, 0),
                    created_at=version.created_at,
                )
                for version in versions
            ],
        )


@dataclass(frozen=True)
class CreateTemplate:
    """Create a template as active version 1."""

    templates: TemplateRepository
    audit: AuditRepository

    async def execute(
        self,
        cmd: CreateTemplateCommand,
        ctx: AuditContext,
    ) -> TemplateResourceDTO:
        """Create the template and return the created version.

        Names are unique **per organization** (SP-09): if a template with the
        same name already exists, return 409 and write nothing.
        """
        ctx.require(EDIT_TEMPLATES_PERMISSION)
        organization_id = ctx.organization_id
        if organization_id is None:  # pragma: no cover - `ctx.require` already prevents it
            raise ForbiddenError("The user does not belong to any organization")

        name = cmd.name.strip()
        if not name:
            raise InvalidOperationError("The template name is required")

        # Run validation **before** writing: a 422 must not leave anything
        # persisted (SP-03, SP-04, SP-05).
        validate_template_instruction(cmd.instruction)
        validate_template_schema(cmd.schema)

        visible_rows = await self.templates.list_visible()
        if _name_taken(visible_rows, organization_id, name):
            raise DuplicateTemplateError(name)

        created = await self.templates.create(
            organization_id=organization_id,
            name=name,
            version=1,
            schema=cmd.schema,
            instruction=cmd.instruction,
        )

        await self.audit.record(
            _event(
                ctx,
                action=TEMPLATE_CREATED_ACTION,
                entity_id=created.id,
                details={"name": name, "version": created.version},
            )
        )
        return _to_resource(created)


@dataclass(frozen=True)
class EditTemplate:
    """Edit a template by creating a new version."""

    templates: TemplateRepository
    audit: AuditRepository

    async def execute(
        self,
        cmd: EditTemplateCommand,
        template_id: UUID,
        ctx: AuditContext,
    ) -> TemplateResourceDTO:
        """Create and return the new version.

        The previous version remains **unchanged** (CA-01): analyses that used
        it continue to reference it.

        The name is **not changed**: any name in the request body is ignored
        (S2).
        """
        ctx.require(EDIT_TEMPLATES_PERMISSION)
        template = await self.templates.get_by_id(template_id)
        if template is None:
            raise NotFoundError("The template does not exist")
        if template.organization_id is None:
            # The system template cannot be edited through the interface (SP-07).
            raise ForbiddenError("System templates cannot be edited from the interface")

        # Run validation **before** writing: a 422 must not leave anything
        # persisted (SP-03, SP-04, SP-05).
        validate_template_instruction(cmd.instruction)
        validate_template_schema(cmd.schema)

        visible_rows = await self.templates.list_visible()
        if _name_taken(
            visible_rows,
            template.organization_id,
            template.name,
            excluded=(template.organization_id, template.name),
        ):
            raise DuplicateTemplateError(template.name)

        new = await self.templates.edit(
            template_id=template.id,
            schema=cmd.schema,
            instruction=cmd.instruction,
        )

        await self.audit.record(
            _event(
                ctx,
                action=TEMPLATE_VERSION_CREATED_ACTION,
                entity_id=new.id,
                details={
                    "name": new.name,
                    "version": new.version,
                    "previous_version": template.version,
                },
            )
        )
        return _to_resource(new)


@dataclass(frozen=True)
class ActivateTemplateVersion:
    """Activate a specific template version."""

    templates: TemplateRepository
    audit: AuditRepository

    async def execute(
        self,
        cmd: ChangeTemplateVersionCommand,
        ctx: AuditContext,
    ) -> TemplateResourceDTO:
        """Activate the version and deactivate the previously active one.

        This is one atomic operation: the unique index ensures that two
        versions cannot remain active (S5, CA-03).
        """
        ctx.require(EDIT_TEMPLATES_PERMISSION)
        template = await _editable_template(self.templates, cmd.template_id, cmd.version)

        activated = await self.templates.change_active_version(
            template_id=template.id,
            version=cmd.version,
            activate=True,
        )

        await self.audit.record(
            _event(
                ctx,
                action=TEMPLATE_ACTIVATED_ACTION,
                entity_id=activated.id,
                details={"name": activated.name, "version": activated.version},
            )
        )
        return _to_resource(activated)


@dataclass(frozen=True)
class DeactivateTemplateVersion:
    """Deactivate a template version."""

    templates: TemplateRepository
    audit: AuditRepository

    async def execute(
        self,
        cmd: ChangeTemplateVersionCommand,
        ctx: AuditContext,
    ) -> TemplateResourceDTO:
        """Deactivate the version.

        A template **may** be left with no active version (EC-06): analyses
        already in progress use the version they hold in memory, and new
        analyses fail with an explicit 422 (SP-12).

        Deactivating a version that is already inactive has no effect.
        """
        ctx.require(EDIT_TEMPLATES_PERMISSION)
        template = await _editable_template(self.templates, cmd.template_id, cmd.version)

        deactivated = await self.templates.change_active_version(
            template_id=template.id,
            version=cmd.version,
            activate=False,
        )

        await self.audit.record(
            _event(
                ctx,
                action=TEMPLATE_DEACTIVATED_ACTION,
                entity_id=deactivated.id,
                details={"name": deactivated.name, "version": deactivated.version},
            )
        )
        return _to_resource(deactivated)


async def _editable_template(
    templates: TemplateRepository,
    template_id: UUID,
    version: int,
) -> ExtractionTemplate:
    """Return the template to modify or raise the corresponding error.

    The order follows ADR-30: check permission first (already done by the use
    case), then look up the row. A missing or invisible template returns 404;
    a system template returns 403 (SP-07, SP-08); a missing version returns
    404.
    """
    template = await templates.get_by_id(template_id)
    if template is None:
        raise NotFoundError("The template does not exist")
    if template.organization_id is None:
        raise ForbiddenError("System templates cannot be edited from the interface")
    visible_rows = await templates.list_visible()
    exists = any(
        candidate.version == version and candidate.organization_id == template.organization_id
        for candidate in _versions_of(visible_rows, template)
    )
    if not exists:
        raise NotFoundError(f"Version {version} of the template does not exist")
    return template


def choose_active_template(
    candidates: list[ExtractionTemplate],
    organization_id: UUID,
) -> ExtractionTemplate | None:
    """Return the organization's active template, or `None` if there is none.

    The organization template **takes precedence** over the system template:
    if the organization has a template but none of its versions is active, the
    result is `None` and the system template is **not** used as a silent
    fallback (HU-11, S10).

    Within each group, the highest version wins: if more than one is active,
    the browser uses the newest one.
    """
    own_rows = [
        candidate for candidate in candidates if candidate.organization_id == organization_id
    ]
    system_rows = [candidate for candidate in candidates if candidate.organization_id is None]
    for group in (own_rows, system_rows):
        if not group:
            continue
        active_rows = [candidate for candidate in group if candidate.active]
        if not active_rows:
            # A template exists, but none of its versions is active: fail
            # analysis with 422 instead of using another template (S10, EC-06).
            return None
        return max(active_rows, key=lambda candidate: (candidate.version, str(candidate.id)))
    return None


def _by_identity(visible_rows: list[ExtractionTemplate]) -> list[ExtractionTemplate]:
    """Return one entry per template: organization templates and system templates.

    A template is identified by the pair **(organization, name)** (S2): its
    versions are separate rows, not separate templates.
    """
    groups: dict[tuple[UUID | None, str], list[ExtractionTemplate]] = {}
    for template in visible_rows:
        groups.setdefault((template.organization_id, template.name), []).append(template)
    chosen = [_chosen(versions) for versions in groups.values()]
    return sorted(
        chosen,
        key=lambda template: (
            template.organization_id is None,
            template.name,
            str(template.id),
        ),
    )


def _chosen(versions: list[ExtractionTemplate]) -> ExtractionTemplate:
    """Return the version representing the template: active, or newest.

    Without an active version, the template still exists: show the newest
    version with `active = false` (EC-06).
    """
    active_rows = [version for version in versions if version.active]
    candidates = active_rows or versions
    return max(candidates, key=lambda version: (version.version, str(version.id)))


def _by_id(visible_rows: list[ExtractionTemplate], template_id: UUID) -> ExtractionTemplate | None:
    """Return the version with that identifier, or `None`."""
    for template in visible_rows:
        if template.id == template_id:
            return template
    return None


def _versions_of(
    visible_rows: list[ExtractionTemplate],
    template: ExtractionTemplate,
) -> list[ExtractionTemplate]:
    """Return rows that are versions of the same template."""
    return [
        version
        for version in visible_rows
        if version.organization_id == template.organization_id and version.name == template.name
    ]


def _name_taken(
    visible_rows: list[ExtractionTemplate],
    organization_id: UUID | None,
    name: str,
    excluded: tuple[UUID | None, str] | None = None,
) -> bool:
    """Return whether another template in the organization has this name.

    A template is identified by **(organization, name)** (S2): two templates
    in the same organization cannot share a name, and the system template does
    not count because it belongs to a different organization (CE-02).

    `excluded` excludes one identity: the template being edited cannot conflict
    with itself.
    """
    for template in visible_rows:
        if template.organization_id != organization_id:
            continue
        if template.name != name:
            continue
        if excluded is not None and (template.organization_id, template.name) == excluded:
            continue
        return True
    return False


def _to_resource(template: ExtractionTemplate) -> TemplateResourceDTO:
    """Map the template row to the response DTO."""
    return TemplateResourceDTO(
        template_id=template.id,
        name=template.name,
        version=template.version,
        active=template.active,
        organization_id=template.organization_id,
        is_system=template.organization_id is None,
        instruction=template.instruction,
        schema=template.schema,
    )


def _event(
    ctx: AuditContext,
    *,
    action: str,
    entity_id: UUID,
    details: dict[str, object] | None = None,
) -> AuditEvent:
    """Build the audit event for a template write."""
    return AuditEvent(
        actor=ctx.name or str(ctx.user_id),
        action=action,
        entity=TEMPLATE_ENTITY,
        user_id=ctx.user_id,
        organization_id=ctx.organization_id,
        entity_id=entity_id,
        details=details,
        ip=ctx.ip,
        user_agent=ctx.user_agent,
    )
