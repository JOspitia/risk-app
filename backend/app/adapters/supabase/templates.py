"""Extraction-template output adapter.

Reads use PostgREST with the **user's JWT**: the RLS policy, not application
code, determines which rows are visible (the actor's organization and system rows).

The repository maps rows, not policies: the use case checks permissions
(`SKILL.md` 9.1).

**Versioning writes use RPC.** Editing a template deactivates the active
version and inserts the new one: if these were separate requests, a failure
in the second would leave the template without an active version. The
PostgreSQL function guarantees atomicity (`SKILL.md` 6.1) and checks
permissions **in its body** (ADR-30, ADR-37).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.columns import TEMPLATE_COLUMNS
from app.domain.errors import (
    ForbiddenError,
    NotFoundError,
    UnexpectedError,
)
from app.domain.ports.templates import PlantillaExtraccion

TABLA_PLANTILLAS = "extraction_templates"

# Tables recording which analyses used a version. Count both: an analysis
# replaced by a reanalysis still used that version (CA-07, S11).
TABLAS_DE_ANALISIS = ("document_analyses", "analysis_history")

# Database RPC functions that version a template.
NOMBRE_FUNCION_EDITAR = "edit_template"
NOMBRE_FUNCION_CAMBIAR_ACTIVA = "activate_template_version"

# Markers used by the Postgres function to reject an operation. Each maps to a
# domain error with its own status: the function reports what happened, and
# this adapter maps it to the API response (`adapters/supabase/jobs.py` does
# the same for its markers).
MARCA_PLANTILLA_NO_ENCONTRADA = "template_not_found"
MARCA_PLANTILLA_DEL_SISTEMA = "system_template_not_editable"
MARCA_VERSION_NO_ENCONTRADA = "version_not_found"
MARCA_SIN_PERMISO = "template_edit_permission_required"


class PlantillaRepositorySupabase:
    """Implement the template port with end-user RLS."""

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def listar_activas(self) -> list[PlantillaExtraccion]:
        """Return active templates visible to the actor.

        Do **not** filter by `organization_id` here: the RLS policy already
        allows the actor's organization and system templates, and adding an
        application filter would duplicate the same decision with a separate rule.
        """
        rows = await self._cliente.seleccionar(
            TABLA_PLANTILLAS,
            TEMPLATE_COLUMNS,
            {
                "active": "eq.true",
                "deleted_at": "is.null",
            },
            orden="version.desc",
        )
        return [_a_plantilla(row) for row in rows]

    async def listar_visibles(self) -> list[PlantillaExtraccion]:
        """Return all visible versions, active or inactive.

        The difference from `listar_activas` is significant: an organization
        template **masks** the system template even when none of its versions
        is active. Inactive versions must also be included to determine this
        (HU-11, S10).
        """
        rows = await self._cliente.seleccionar(
            TABLA_PLANTILLAS,
            TEMPLATE_COLUMNS,
            {"deleted_at": "is.null"},
            orden="version.desc",
        )
        return [_a_plantilla(row) for row in rows]

    async def obtener_por_id(self, template_id: UUID) -> PlantillaExtraccion | None:
        """Return the version with this identifier, or `None` if not visible.

        "Not visible" and "does not exist" are equivalent: RLS has already
        filtered out rows belonging to another organization (SP-06).
        """
        rows = await self._cliente.seleccionar(
            TABLA_PLANTILLAS,
            TEMPLATE_COLUMNS,
            {"id": f"eq.{template_id}", "deleted_at": "is.null"},
            limite=1,
        )
        if not rows:
            return None
        return _a_plantilla(rows[0])

    async def contar_analisis(self, plantilla_ids: Sequence[UUID]) -> dict[UUID, int]:
        """Count analyses that used each version.

        Count only analyses **visible to the actor**: the `document_analyses`
        RLS policy determines visibility, not application code.
        """
        if not plantilla_ids:
            return {}
        ids = ",".join(str(template_id) for template_id in plantilla_ids)
        conteo: dict[UUID, int] = {}
        for tabla in TABLAS_DE_ANALISIS:
            rows = await self._cliente.seleccionar(
                tabla,
                "template_id",
                {"template_id": f"in.({ids})"},
            )
            for row in rows:
                identificador = row.get("template_id")
                if identificador is None:
                    continue
                key = UUID(str(identificador))
                conteo[key] = conteo.get(key, 0) + 1
        return conteo

    async def create(
        self,
        *,
        organization_id: UUID,
        name: str,
        version: int,
        esquema: dict[str, Any],
        instruccion: str,
    ) -> PlantillaExtraccion:
        """Create version 1 of a template as active.

        The backend generates the identifier so it can return the created row.
        The database can also generate it, but then the row would need to be
        read again to retrieve it.
        """
        template_id = uuid4()
        await self._cliente.insertar(
            TABLA_PLANTILLAS,
            {
                "id": str(template_id),
                "organization_id": str(organization_id),
                "name": name,
                "version": version,
                "schema": esquema,
                "instruction": instruccion,
                "active": True,
            },
        )
        creada = await self.obtener_por_id(template_id)
        if creada is None:  # pragma: no cover - the row was just inserted
            raise UnexpectedError("Could not read the template that was created")
        return creada

    async def editar(
        self,
        *,
        plantilla_id: UUID,
        esquema: dict[str, Any],
        instruccion: str,
    ) -> PlantillaExtraccion:
        """Create a new version and deactivate the previously active one.

        This is **one atomic operation**: if insertion fails, the previous
        version remains active (CA-06).
        """
        row = await self._llamar(
            NOMBRE_FUNCION_EDITAR,
            {
                "p_template_id": str(plantilla_id),
                "p_schema": esquema,
                "p_instruction": instruccion,
            },
        )
        return _a_plantilla(row)

    async def cambiar_version_activa(
        self,
        *,
        plantilla_id: UUID,
        version: int,
        activar: bool,
    ) -> PlantillaExtraccion:
        """Activate or deactivate a template version.

        This is also one atomic operation: activation deactivates the current
        version and activates the selected one (SP-10).
        """
        row = await self._llamar(
            NOMBRE_FUNCION_CAMBIAR_ACTIVA,
            {
                "p_template_id": str(plantilla_id),
                "p_version": version,
                "p_activate": activar,
            },
        )
        return _a_plantilla(row)

    async def _llamar(self, funcion: str, body: dict[str, Any]) -> dict[str, Any]:
        """Call the RPC and map its rejections to domain errors.

        The PostgreSQL function determines what happened and returns a marker;
        this adapter maps it to the corresponding error. Domain errors are
        **not wrapped**: each retains its status and code (`SKILL.md` 12.6).
        """
        try:
            row = await self._cliente.llamar_rpc(funcion, body)
        except UnexpectedError as error:
            detail = error.detail or ""
            if MARCA_PLANTILLA_NO_ENCONTRADA in detail:
                raise NotFoundError("The template does not exist") from error
            if MARCA_PLANTILLA_DEL_SISTEMA in detail:
                raise ForbiddenError(
                    "System templates cannot be edited from the interface"
                ) from error
            if MARCA_VERSION_NO_ENCONTRADA in detail:
                raise NotFoundError("The template version does not exist") from error
            if MARCA_SIN_PERMISO in detail:
                raise ForbiddenError("The 'templates.edit' permission is required") from error
            raise
        if not isinstance(row, dict):
            raise UnexpectedError("The operation did not return the template")
        return row


def _a_plantilla(row: dict[str, Any]) -> PlantillaExtraccion:
    """Map a row from `extraction_templates` to the port object."""
    organization_id = row.get("organization_id")
    schema = row.get("schema")
    return PlantillaExtraccion(
        id=UUID(str(row["id"])),
        organization_id=UUID(str(organization_id)) if organization_id else None,
        name=str(row.get("name") or ""),
        version=int(row.get("version") or 1),
        instruccion=str(row.get("instruction") or ""),
        esquema=dict(schema) if isinstance(schema, dict) else {},
        active=bool(row.get("active", True)),
        creado_en=_a_instante(row.get("created_at")),
    )


def _a_instante(value: Any) -> datetime | None:
    """Convert the timestamp column to a timezone-aware instant.

    PostgREST may return it as ISO-8601 text; the domain expects a `datetime`.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:  # pragma: no cover - the database returns ISO-8601
        return None
