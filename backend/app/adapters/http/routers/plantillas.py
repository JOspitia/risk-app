"""Rutas HTTP de las plantillas de extraccion."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.adapters.http.deps import (
    caso_consultar_plantilla_activa,
    contexto_auditoria,
    requiere_perfil,
)
from app.adapters.http.responses import Respuesta
from app.adapters.http.schemas.plantillas import PlantillaActivaResource
from app.application.audit.contexto import AuditContext
from app.application.dto.perfil import PerfilDTO
from app.application.use_cases.plantillas import ConsultarPlantillaActiva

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
    """
    resultado = await caso.ejecutar(ctx)
    return Respuesta.ok(
        PlantillaActivaResource.desde_dto(resultado),
        mensaje="Plantilla activa",
    )
