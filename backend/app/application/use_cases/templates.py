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
`organizacion_id`) is used as a fallback for organizations that have not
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
    CambiarVersionPlantillaCommand,
    CrearPlantillaCommand,
    EditarPlantillaCommand,
    OpcionFiltroPlantillaDTO,
    PlantillaDetalleDTO,
    PlantillaResourceDTO,
    PlantillaVersionDTO,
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
from app.domain.ports.templates import PlantillaExtraccion, PlantillaRepository
from app.domain.services.template_schema_validation import (
    validate_template_instruction,
    validate_template_schema,
)

# Permission to **view** available templates. Granted to all three roles.
PERMISO_VER_PLANTILLAS = "templates.view"

# Permission to **edit** templates: create, version, activate, and deactivate.
# Granted to **admins only** (the matrix is stored as data).
PERMISO_EDITAR_PLANTILLAS = "templates.edit"

# Audit-log actions. The pattern is `entity.verb` (HU-11).
ACCION_PLANTILLA_CREADA = "plantilla.creada"
ACCION_PLANTILLA_VERSION_CREADA = "plantilla.version_creada"
ACCION_PLANTILLA_ACTIVADA = "plantilla.activada"
ACCION_PLANTILLA_DESACTIVADA = "plantilla.desactivada"

# Entity recorded in the audit log.
ENTIDAD_PLANTILLA = "plantilla"


@dataclass(frozen=True)
class PlantillaActivaDTO:
    """Template used by the browser to build the prompt and schema."""

    plantilla_id: UUID
    version: int
    instruccion: str
    esquema: dict[str, Any]


@dataclass(frozen=True)
class ConsultarPlantillaActiva:
    """Active template for the actor's organization."""

    templates: PlantillaRepository

    async def execute(self, ctx: AuditContext) -> PlantillaActivaDTO:
        """Return the active template, or 404 if the organization has none.

        Return 422 if it has a template but **none of its versions is active**:
        the error is explicit instead of silently falling back to the system
        template (HU-11, S10).
        """
        ctx.require(PERMISO_VER_PLANTILLAS)
        organization_id = ctx.organization_id
        if organization_id is None:  # pragma: no cover - `ctx.exige` ya lo impide
            raise ActiveTemplateNotFoundError()

        visibles = await self.templates.listar_visibles()
        candidata = elegir_plantilla_activa(visibles, organization_id)
        if candidata is None:
            # Visible templates exist, but none has an active version: the
            # organization template takes precedence over the system template,
            # so analysis cannot continue (S10, SP-11, EC-06).
            if visibles:
                raise TemplateWithoutActiveVersionError()
            raise ActiveTemplateNotFoundError()

        return PlantillaActivaDTO(
            plantilla_id=candidata.id,
            version=candidata.version,
            instruccion=candidata.instruccion,
            esquema=candidata.esquema,
        )


@dataclass(frozen=True)
class ListarPlantillas:
    """Templates visible to the actor's organization."""

    templates: PlantillaRepository

    async def execute(self, ctx: AuditContext) -> list[PlantillaResourceDTO]:
        """Return one entry per template, including its version and active state.

        Visible templates include those belonging to the actor's organization
        and system templates. Each entry identifies its organization so the
        interface can distinguish them (CE-02) and prioritize the organization
        template in the selector.
        """
        ctx.require(PERMISO_VER_PLANTILLAS)
        visibles = await self.templates.listar_visibles()
        return [_a_resource(template) for template in _por_identidad(visibles)]


@dataclass(frozen=True)
class ListarOpcionesFiltroPlantillas:
    """Visible versions used to filter documents by their analyses."""

    templates: PlantillaRepository

    async def execute(self, ctx: AuditContext) -> list[OpcionFiltroPlantillaDTO]:
        ctx.require(PERMISO_VER_PLANTILLAS)
        visibles = await self.templates.listar_visibles()
        conteos = await self.templates.contar_analisis([row.id for row in visibles])
        ordenadas = sorted(visibles, key=lambda row: (row.name, row.version))
        opciones = [
            OpcionFiltroPlantillaDTO(
                plantilla_id=row.id,
                name=row.name,
                version=row.version,
                active=row.active,
                es_del_sistema=row.organization_id is None,
                analysis=conteos[row.id],
            )
            for row in ordenadas
            if conteos.get(row.id, 0) > 0
        ]
        return opciones


@dataclass(frozen=True)
class ObtenerPlantilla:
    """Template details, including its version history."""

    templates: PlantillaRepository

    async def execute(self, plantilla_id: UUID, ctx: AuditContext) -> PlantillaDetalleDTO:
        """Return the template and its versions, newest first.

        Each version reports **how many analyses used it**: deactivation does
        not delete analyses, and the history provides the evidence (CA-07, S11).

        Return 404 if the template does not exist or is not visible (SP-06,
        SP-08). The response does not confirm whether that identifier exists
        in another organization.
        """
        ctx.require(PERMISO_VER_PLANTILLAS)
        visibles = await self.templates.listar_visibles()
        template = _por_id(visibles, plantilla_id)
        if template is None:
            raise NotFoundError("The template does not exist")

        versiones = sorted(
            _versiones_de(visibles, template),
            key=lambda version: version.version,
            reverse=True,
        )
        conteos = await self.templates.contar_analisis([version.id for version in versiones])
        current = _elegida(versiones)

        return PlantillaDetalleDTO(
            plantilla_id=current.id,
            name=current.name,
            version=current.version,
            active=current.active,
            organization_id=current.organization_id,
            es_del_sistema=current.organization_id is None,
            versiones=[
                PlantillaVersionDTO(
                    version=version.version,
                    active=version.active,
                    instruccion=version.instruccion,
                    esquema=version.esquema,
                    analysis=conteos.get(version.id, 0),
                    creado_en=version.creado_en,
                )
                for version in versiones
            ],
        )


@dataclass(frozen=True)
class CrearPlantilla:
    """Create a template as active version 1."""

    templates: PlantillaRepository
    audit: AuditRepository

    async def execute(
        self,
        cmd: CrearPlantillaCommand,
        ctx: AuditContext,
    ) -> PlantillaResourceDTO:
        """Create the template and return the created version.

        Names are unique **per organization** (SP-09): if a template with the
        same name already exists, return 409 and write nothing.
        """
        ctx.require(PERMISO_EDITAR_PLANTILLAS)
        organization_id = ctx.organization_id
        if organization_id is None:  # pragma: no cover - `ctx.exige` ya lo impide
            raise ForbiddenError("The user does not belong to any organization")

        name = cmd.name.strip()
        if not name:
            raise InvalidOperationError("The template name is required")

        # Run validation **before** writing: a 422 must not leave anything
        # persisted (SP-03, SP-04, SP-05).
        validate_template_instruction(cmd.instruccion)
        validate_template_schema(cmd.esquema)

        visibles = await self.templates.listar_visibles()
        if _nombre_ocupado(visibles, organization_id, name):
            raise DuplicateTemplateError(name)

        creada = await self.templates.create(
            organization_id=organization_id,
            name=name,
            version=1,
            esquema=cmd.esquema,
            instruccion=cmd.instruccion,
        )

        await self.audit.record(
            _evento(
                ctx,
                action=ACCION_PLANTILLA_CREADA,
                entidad_id=creada.id,
                details={"nombre": name, "version": creada.version},
            )
        )
        return _a_resource(creada)


@dataclass(frozen=True)
class EditarPlantilla:
    """Edit a template by creating a new version."""

    templates: PlantillaRepository
    audit: AuditRepository

    async def execute(
        self,
        cmd: EditarPlantillaCommand,
        plantilla_id: UUID,
        ctx: AuditContext,
    ) -> PlantillaResourceDTO:
        """Create and return the new version.

        The previous version remains **unchanged** (CA-01): analyses that used
        it continue to reference it.

        The name is **not changed**: any name in the request body is ignored
        (S2).
        """
        ctx.require(PERMISO_EDITAR_PLANTILLAS)
        template = await self.templates.obtener_por_id(plantilla_id)
        if template is None:
            raise NotFoundError("The template does not exist")
        if template.organization_id is None:
            # The system template cannot be edited through the interface (SP-07).
            raise ForbiddenError("System templates cannot be edited from the interface")

        # Run validation **before** writing: a 422 must not leave anything
        # persisted (SP-03, SP-04, SP-05).
        validate_template_instruction(cmd.instruccion)
        validate_template_schema(cmd.esquema)

        visibles = await self.templates.listar_visibles()
        if _nombre_ocupado(
            visibles,
            template.organization_id,
            template.name,
            excepto=(template.organization_id, template.name),
        ):
            raise DuplicateTemplateError(template.name)

        new = await self.templates.editar(
            plantilla_id=template.id,
            esquema=cmd.esquema,
            instruccion=cmd.instruccion,
        )

        await self.audit.record(
            _evento(
                ctx,
                action=ACCION_PLANTILLA_VERSION_CREADA,
                entidad_id=new.id,
                details={
                    "nombre": new.name,
                    "version": new.version,
                    "version_anterior": template.version,
                },
            )
        )
        return _a_resource(new)


@dataclass(frozen=True)
class ActivarVersionPlantilla:
    """Activate a specific template version."""

    templates: PlantillaRepository
    audit: AuditRepository

    async def execute(
        self,
        cmd: CambiarVersionPlantillaCommand,
        ctx: AuditContext,
    ) -> PlantillaResourceDTO:
        """Activate the version and deactivate the previously active one.

        This is one atomic operation: the unique index ensures that two
        versions cannot remain active (S5, CA-03).
        """
        ctx.require(PERMISO_EDITAR_PLANTILLAS)
        template = await _plantilla_editable(self.templates, cmd.plantilla_id, cmd.version)

        activada = await self.templates.cambiar_version_activa(
            plantilla_id=template.id,
            version=cmd.version,
            activar=True,
        )

        await self.audit.record(
            _evento(
                ctx,
                action=ACCION_PLANTILLA_ACTIVADA,
                entidad_id=activada.id,
                details={"nombre": activada.name, "version": activada.version},
            )
        )
        return _a_resource(activada)


@dataclass(frozen=True)
class DesactivarVersionPlantilla:
    """Deactivate a template version."""

    templates: PlantillaRepository
    audit: AuditRepository

    async def execute(
        self,
        cmd: CambiarVersionPlantillaCommand,
        ctx: AuditContext,
    ) -> PlantillaResourceDTO:
        """Deactivate the version.

        A template **may** be left with no active version (EC-06): analyses
        already in progress use the version they hold in memory, and new
        analyses fail with an explicit 422 (SP-12).

        Deactivating a version that is already inactive has no effect.
        """
        ctx.require(PERMISO_EDITAR_PLANTILLAS)
        template = await _plantilla_editable(self.templates, cmd.plantilla_id, cmd.version)

        desactivada = await self.templates.cambiar_version_activa(
            plantilla_id=template.id,
            version=cmd.version,
            activar=False,
        )

        await self.audit.record(
            _evento(
                ctx,
                action=ACCION_PLANTILLA_DESACTIVADA,
                entidad_id=desactivada.id,
                details={"nombre": desactivada.name, "version": desactivada.version},
            )
        )
        return _a_resource(desactivada)


async def _plantilla_editable(
    templates: PlantillaRepository,
    plantilla_id: UUID,
    version: int,
) -> PlantillaExtraccion:
    """Return the template to modify or raise the corresponding error.

    The order follows ADR-30: check permission first (already done by the use
    case), then look up the row. A missing or invisible template returns 404;
    a system template returns 403 (SP-07, SP-08); a missing version returns
    404.
    """
    template = await templates.obtener_por_id(plantilla_id)
    if template is None:
        raise NotFoundError("The template does not exist")
    if template.organization_id is None:
        raise ForbiddenError("System templates cannot be edited from the interface")
    visibles = await templates.listar_visibles()
    existe = any(
        candidate.version == version and candidate.organization_id == template.organization_id
        for candidate in _versiones_de(visibles, template)
    )
    if not existe:
        raise NotFoundError(f"La version {version} de la plantilla no existe")
    return template


def elegir_plantilla_activa(
    candidatas: list[PlantillaExtraccion],
    organization_id: UUID,
) -> PlantillaExtraccion | None:
    """Return the organization's active template, or `None` if there is none.

    The organization template **takes precedence** over the system template:
    if the organization has a template but none of its versions is active, the
    result is `None` and the system template is **not** used as a silent
    fallback (HU-11, S10).

    Within each group, the highest version wins: if more than one is active,
    the browser uses the newest one.
    """
    propias = [
        candidata for candidata in candidatas if candidata.organization_id == organization_id
    ]
    del_sistema = [candidata for candidata in candidatas if candidata.organization_id is None]
    for grupo in (propias, del_sistema):
        if not grupo:
            continue
        activas = [candidata for candidata in grupo if candidata.active]
        if not activas:
            # A template exists, but none of its versions is active: fail
            # analysis with 422 instead of using another template (S10, EC-06).
            return None
        return max(activas, key=lambda candidata: (candidata.version, str(candidata.id)))
    return None


def _por_identidad(visibles: list[PlantillaExtraccion]) -> list[PlantillaExtraccion]:
    """Return one entry per template: organization templates and system templates.

    A template is identified by the pair **(organization, name)** (S2): its
    versions are separate rows, not separate templates.
    """
    grupos: dict[tuple[UUID | None, str], list[PlantillaExtraccion]] = {}
    for template in visibles:
        grupos.setdefault((template.organization_id, template.name), []).append(template)
    elegidas = [_elegida(versiones) for versiones in grupos.values()]
    return sorted(
        elegidas,
        key=lambda template: (
            template.organization_id is None,
            template.name,
            str(template.id),
        ),
    )


def _elegida(versiones: list[PlantillaExtraccion]) -> PlantillaExtraccion:
    """Return the version representing the template: active, or newest.

    Without an active version, the template still exists: show the newest
    version with `activa = false` (EC-06).
    """
    activas = [version for version in versiones if version.active]
    candidatas = activas or versiones
    return max(candidatas, key=lambda version: (version.version, str(version.id)))


def _por_id(visibles: list[PlantillaExtraccion], plantilla_id: UUID) -> PlantillaExtraccion | None:
    """Return the version with that identifier, or `None`."""
    for template in visibles:
        if template.id == plantilla_id:
            return template
    return None


def _versiones_de(
    visibles: list[PlantillaExtraccion],
    template: PlantillaExtraccion,
) -> list[PlantillaExtraccion]:
    """Return rows that are versions of the same template."""
    return [
        version
        for version in visibles
        if version.organization_id == template.organization_id
        and version.name == template.name
    ]


def _nombre_ocupado(
    visibles: list[PlantillaExtraccion],
    organization_id: UUID | None,
    name: str,
    excepto: tuple[UUID | None, str] | None = None,
) -> bool:
    """Return whether another template in the organization has this name.

    A template is identified by **(organization, name)** (S2): two templates
    in the same organization cannot share a name, and the system template does
    not count because it belongs to a different organization (CE-02).

    `excepto` excludes one identity: the template being edited cannot conflict
    with itself.
    """
    for template in visibles:
        if template.organization_id != organization_id:
            continue
        if template.name != name:
            continue
        if excepto is not None and (template.organization_id, template.name) == excepto:
            continue
        return True
    return False


def _a_resource(template: PlantillaExtraccion) -> PlantillaResourceDTO:
    """Map the template row to the response DTO."""
    return PlantillaResourceDTO(
        plantilla_id=template.id,
        name=template.name,
        version=template.version,
        active=template.active,
        organization_id=template.organization_id,
        es_del_sistema=template.organization_id is None,
        instruccion=template.instruccion,
        esquema=template.esquema,
    )


def _evento(
    ctx: AuditContext,
    *,
    action: str,
    entidad_id: UUID,
    details: dict[str, object] | None = None,
) -> AuditEvent:
    """Build the audit event for a template write."""
    return AuditEvent(
        actor=ctx.name or str(ctx.user_id),
        action=action,
        entity=ENTIDAD_PLANTILLA,
        user_id=ctx.user_id,
        organization_id=ctx.organization_id,
        entidad_id=entidad_id,
        details=details,
        ip=ctx.ip,
        user_agent=ctx.user_agent,
    )
