"""Rutas HTTP de las plantillas de extraccion."""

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
from app.adapters.http.schemas.plantillas import (
    CrearPlantillaRequest,
    EditarPlantillaRequest,
    OpcionFiltroPlantillaResource,
    PlantillaActivaResource,
    PlantillaDetalleResource,
    PlantillaResource,
)
from app.application.audit.contexto import AuditContext
from app.application.dto.perfil import PerfilDTO
from app.application.dto.plantillas import CambiarVersionPlantillaCommand
from app.application.use_cases.plantillas import (
    ActivarVersionPlantilla,
    ConsultarPlantillaActiva,
    CrearPlantilla,
    DesactivarVersionPlantilla,
    EditarPlantilla,
    ListarOpcionesFiltroPlantillas,
    ListarPlantillas,
    ObtenerPlantilla,
)

router = APIRouter(prefix="/api/v1/plantillas", tags=["plantillas"])


@router.get(
    "/activa",
    response_model=Respuesta[PlantillaActivaResource],
)
async def consultar_plantilla_activa(
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ConsultarPlantillaActiva = Depends(caso_consultar_plantilla_activa),
) -> Respuesta[PlantillaActivaResource]:
    """La plantilla activa de la organizacion.

    Es la que el navegador usa para armar el prompt y el JSON Schema: sin
    ella, el cliente no puede inventar el esquema (SP-08).

    Y 422 cuando la organizacion tiene plantilla pero **ninguna version
    activa**: la plantilla de la organizacion tapona a la del sistema
    (HU-11, S10).
    """
    resultado = await caso.ejecutar(ctx)
    return Respuesta.ok(
        PlantillaActivaResource.desde_dto(resultado),
        mensaje="Plantilla activa",
    )


@router.get(
    "",
    response_model=Respuesta[list[PlantillaResource]],
)
async def listar_plantillas(
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarPlantillas = Depends(caso_listar_plantillas),
) -> Respuesta[list[PlantillaResource]]:
    """Las plantillas visibles: las de la organizacion y las del sistema.

    Cada una dice su version, si esta activa y de que organizacion es
    (EC-02).
    """
    resultado = await caso.ejecutar(ctx)
    return Respuesta.ok(
        [PlantillaResource.desde_dto(plantilla) for plantilla in resultado],
        mensaje="Plantillas",
    )


@router.post(
    "",
    response_model=Respuesta[PlantillaResource],
    status_code=status.HTTP_201_CREATED,
)
async def crear_plantilla(
    cmd: CrearPlantillaRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: CrearPlantilla = Depends(caso_crear_plantilla),
) -> Respuesta[PlantillaResource]:
    """Crea una plantilla: version 1, activa.

    El nombre es unico por organizacion: si ya existe una con ese nombre, la
    respuesta es 409 (SP-09).
    """
    resultado = await caso.ejecutar(cmd.a_command(), ctx)
    return Respuesta.ok(
        PlantillaResource.desde_dto(resultado),
        mensaje="Plantilla creada",
    )


@router.get(
    "/opciones-filtro",
    response_model=Respuesta[list[OpcionFiltroPlantillaResource]],
)
async def listar_opciones_filtro_plantillas(
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarOpcionesFiltroPlantillas = Depends(caso_listar_opciones_filtro_plantillas),
) -> Respuesta[list[OpcionFiltroPlantillaResource]]:
    """Versiones de plantilla visibles, para filtros de documentos e historicos."""
    resultado = await caso.ejecutar(ctx)
    return Respuesta.ok(
        [OpcionFiltroPlantillaResource.desde_dto(opcion) for opcion in resultado],
        mensaje="Opciones de filtro de plantillas",
    )


@router.get(
    "/{plantilla_id}",
    response_model=Respuesta[PlantillaDetalleResource],
)
async def obtener_plantilla(
    plantilla_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerPlantilla = Depends(caso_obtener_plantilla),
) -> Respuesta[PlantillaDetalleResource]:
    """El detalle de una plantilla: sus versiones y cuantos analisis uso cada una.

    Las versiones van de la mas nueva a la mas vieja (HU-11, 7.1).
    """
    resultado = await caso.ejecutar(plantilla_id, ctx)
    return Respuesta.ok(
        PlantillaDetalleResource.desde_dto(resultado),
        mensaje="Plantilla",
    )


@router.put(
    "/{plantilla_id}",
    response_model=Respuesta[PlantillaResource],
)
async def editar_plantilla(
    plantilla_id: UUID,
    cmd: EditarPlantillaRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: EditarPlantilla = Depends(caso_editar_plantilla),
) -> Respuesta[PlantillaResource]:
    """Edita una plantilla creando una version nueva.

    La version anterior queda **intacta**: los analisis que la usaron siguen
    apuntando a ella (CA-01). La plantilla del sistema no se edita desde la
    interfaz: es 403 (SP-07).
    """
    resultado = await caso.ejecutar(cmd.a_command(), plantilla_id, ctx)
    return Respuesta.ok(
        PlantillaResource.desde_dto(resultado),
        mensaje="Plantilla actualizada",
    )


@router.put(
    "/{plantilla_id}/versiones/{version}/activar",
    response_model=Respuesta[PlantillaResource],
)
async def activar_version_plantilla(
    plantilla_id: UUID,
    version: int,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ActivarVersionPlantilla = Depends(caso_activar_version_plantilla),
) -> Respuesta[PlantillaResource]:
    """Activa una version: desactiva la que estaba activa y activa la elegida.

    Es una sola operacion atomica, y el indice unico garantiza que no
    queden dos activas (CA-03).
    """
    resultado = await caso.ejecutar(
        CambiarVersionPlantillaCommand(
            plantilla_id=plantilla_id,
            version=version,
            activar=True,
        ),
        ctx,
    )
    return Respuesta.ok(
        PlantillaResource.desde_dto(resultado),
        mensaje="Version activada",
    )


@router.put(
    "/{plantilla_id}/versiones/{version}/desactivar",
    response_model=Respuesta[PlantillaResource],
)
async def desactivar_version_plantilla(
    plantilla_id: UUID,
    version: int,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: DesactivarVersionPlantilla = Depends(caso_desactivar_version_plantilla),
) -> Respuesta[PlantillaResource]:
    """Desactiva una version.

    Se permite dejar la plantilla sin ninguna version activa: los analisis
    nuevos fallan con 422 explicito, no con un error generico (EC-06, SP-12).
    """
    resultado = await caso.ejecutar(
        CambiarVersionPlantillaCommand(
            plantilla_id=plantilla_id,
            version=version,
            activar=False,
        ),
        ctx,
    )
    return Respuesta.ok(
        PlantillaResource.desde_dto(resultado),
        mensaje="Version desactivada",
    )
