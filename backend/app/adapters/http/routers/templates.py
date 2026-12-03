"""HTTP routes for extraction templates."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.adapters.http.deps import (
    caso_activar_version_plantilla,
    caso_consultar_plantilla_activa,
    caso_crear_plantilla,
    caso_desactivar_version_plantilla,
    caso_editar_plantilla,
    caso_listar_opciones_filtro_plantillas,
    caso_listar_plantillas,
    caso_obtener_plantilla,
    contexto_auditoria,
    requiere_perfil,
)
from app.adapters.http.responses import Respuesta
from app.adapters.http.schemas.templates import (
    CrearPlantillaRequest,
    EditarPlantillaRequest,
    OpcionFiltroPlantillaResource,
    PlantillaActivaResource,
    PlantillaDetalleResource,
    PlantillaResource,
)
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.dto.templates import CambiarVersionPlantillaCommand
from app.application.use_cases.templates import (
    ActivarVersionPlantilla,
    ConsultarPlantillaActiva,
    CrearPlantilla,
    DesactivarVersionPlantilla,
    EditarPlantilla,
    ListarOpcionesFiltroPlantillas,
    ListarPlantillas,
    ObtenerPlantilla,
)

router = APIRouter(prefix="/api/v1/templates", tags=["templates"])


@router.get(
    "/active",
    response_model=Respuesta[PlantillaActivaResource],
)
async def consultar_plantilla_activa(
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ConsultarPlantillaActiva = Depends(caso_consultar_plantilla_activa),
) -> Respuesta[PlantillaActivaResource]:
    """Return the organization's active template.

    Es la que el navegador usa para armar el prompt y el JSON Schema: sin
    ella, el cliente no puede inventar el esquema (SP-08).

    Y 422 cuando la organizacion tiene plantilla pero **ninguna version
    activa**: la plantilla de la organizacion tapona a la del sistema
    (HU-11, S10).
    """
    result = await caso.execute(ctx)
    return Respuesta.ok(
        PlantillaActivaResource.from_dto(result),
        message="Active template",
    )


@router.get(
    "",
    response_model=Respuesta[list[PlantillaResource]],
)
async def listar_plantillas(
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarPlantillas = Depends(caso_listar_plantillas),
) -> Respuesta[list[PlantillaResource]]:
    """List visible organization and system templates.

    Cada una dice su version, si esta activa y de que organizacion es
    (EC-02).
    """
    result = await caso.execute(ctx)
    return Respuesta.ok(
        [PlantillaResource.from_dto(template) for template in result],
        message="Templates",
    )


@router.post(
    "",
    response_model=Respuesta[PlantillaResource],
    status_code=status.HTTP_201_CREATED,
)
async def crear_plantilla(
    cmd: CrearPlantillaRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: CrearPlantilla = Depends(caso_crear_plantilla),
) -> Respuesta[PlantillaResource]:
    """Create a template as active version 1.

    El nombre es unico por organizacion: si ya existe una con ese nombre, la
    respuesta es 409 (SP-09).
    """
    result = await caso.execute(cmd.to_command(), ctx)
    return Respuesta.ok(
        PlantillaResource.from_dto(result),
        message="Template created",
    )


@router.get(
    "/filter-options",
    response_model=Respuesta[list[OpcionFiltroPlantillaResource]],
)
async def listar_opciones_filtro_plantillas(
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarOpcionesFiltroPlantillas = Depends(caso_listar_opciones_filtro_plantillas),
) -> Respuesta[list[OpcionFiltroPlantillaResource]]:
    """List visible template versions for document and history filters."""
    result = await caso.execute(ctx)
    return Respuesta.ok(
        [OpcionFiltroPlantillaResource.from_dto(opcion) for opcion in result],
        message="Template filter options",
    )


@router.get(
    "/{template_id}",
    response_model=Respuesta[PlantillaDetalleResource],
)
async def obtener_plantilla(
    template_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerPlantilla = Depends(caso_obtener_plantilla),
) -> Respuesta[PlantillaDetalleResource]:
    """Return template details, including versions and analysis counts.

    Las versiones van de la mas nueva a la mas vieja (HU-11, 7.1).
    """
    result = await caso.execute(template_id, ctx)
    return Respuesta.ok(
        PlantillaDetalleResource.from_dto(result),
        message="Template",
    )


@router.put(
    "/{template_id}",
    response_model=Respuesta[PlantillaResource],
)
async def editar_plantilla(
    template_id: UUID,
    cmd: EditarPlantillaRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: EditarPlantilla = Depends(caso_editar_plantilla),
) -> Respuesta[PlantillaResource]:
    """Edit a template by creating a new version.

    La version anterior queda **intacta**: los analisis que la usaron siguen
    apuntando a ella (CA-01). La plantilla del sistema no se edita desde la
    interfaz: es 403 (SP-07).
    """
    result = await caso.execute(cmd.to_command(), template_id, ctx)
    return Respuesta.ok(
        PlantillaResource.from_dto(result),
        message="Template updated",
    )


@router.put(
    "/{template_id}/versions/{version}/activate",
    response_model=Respuesta[PlantillaResource],
)
async def activar_version_plantilla(
    template_id: UUID,
    version: int,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ActivarVersionPlantilla = Depends(caso_activar_version_plantilla),
) -> Respuesta[PlantillaResource]:
    """Activate a version, deactivating the current one.

    Es una sola operacion atomica, y el indice unico garantiza que no
    queden dos activas (CA-03).
    """
    result = await caso.execute(
        CambiarVersionPlantillaCommand(
            plantilla_id=template_id,
            version=version,
            activar=True,
        ),
        ctx,
    )
    return Respuesta.ok(
        PlantillaResource.from_dto(result),
        message="Version activated",
    )


@router.put(
    "/{template_id}/versions/{version}/deactivate",
    response_model=Respuesta[PlantillaResource],
)
async def desactivar_version_plantilla(
    template_id: UUID,
    version: int,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: DesactivarVersionPlantilla = Depends(caso_desactivar_version_plantilla),
) -> Respuesta[PlantillaResource]:
    """Deactivate a template version.

    Se permite dejar la plantilla sin ninguna version activa: los analisis
    nuevos fallan con 422 explicito, no con un error generico (EC-06, SP-12).
    """
    result = await caso.execute(
        CambiarVersionPlantillaCommand(
            plantilla_id=template_id,
            version=version,
            activar=False,
        ),
        ctx,
    )
    return Respuesta.ok(
        PlantillaResource.from_dto(result),
        message="Version deactivated",
    )
