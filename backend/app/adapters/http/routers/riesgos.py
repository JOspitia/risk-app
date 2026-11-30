"""Endpoints del portafolio y ciclo de vida de riesgos (HU-13)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.adapters.http.deps import (
    caso_actualizar_riesgo,
    caso_listar_aceptaciones_riesgo,
    caso_listar_riesgos,
    caso_listar_seguimientos_riesgo,
    caso_obtener_riesgo,
    caso_registrar_seguimiento_riesgo,
    caso_resumen_riesgos,
    contexto_auditoria,
    requiere_perfil,
)
from app.adapters.http.responses import Respuesta, RespuestaPaginada
from app.adapters.http.schemas.riesgos import (
    GestionRiesgoRequest,
    HistorialRiesgoResource,
    ResumenRiesgosResource,
    RiesgoDetalleResource,
    RiesgoResource,
    SeguimientoRequest,
)
from app.application.audit.contexto import AuditContext
from app.application.dto.perfil import PerfilDTO
from app.application.use_cases.riesgos import (
    ActualizarRiesgo,
    ListarAceptaciones,
    ListarRiesgos,
    ListarSeguimientos,
    ObtenerResumenRiesgos,
    ObtenerRiesgo,
    RegistrarSeguimiento,
)

router = APIRouter(prefix="/api/v1/riesgos", tags=["riesgos"])


@router.get("/resumen", response_model=Respuesta[ResumenRiesgosResource])
async def resumen_riesgos(
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerResumenRiesgos = Depends(caso_resumen_riesgos),
) -> Respuesta[ResumenRiesgosResource]:
    resultado = await caso.ejecutar(ctx)
    return Respuesta.ok(ResumenRiesgosResource.desde_dto(resultado), "Resumen de riesgos")


@router.get("/seguimientos", response_model=Respuesta[list[RiesgoResource]])
async def seguimientos_pendientes(
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarSeguimientos = Depends(caso_listar_seguimientos_riesgo),
) -> Respuesta[list[RiesgoResource]]:
    resultado = await caso.ejecutar(ctx)
    return Respuesta.ok([RiesgoResource.desde_dto(x) for x in resultado], "Seguimientos pendientes")


@router.get("/aceptaciones", response_model=Respuesta[list[RiesgoResource]])
async def aceptaciones(
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarAceptaciones = Depends(caso_listar_aceptaciones_riesgo),
) -> Respuesta[list[RiesgoResource]]:
    resultado = await caso.ejecutar(ctx)
    return Respuesta.ok([RiesgoResource.desde_dto(x) for x in resultado], "Aceptaciones")


@router.get("", response_model=RespuestaPaginada[list[RiesgoResource]])
async def listar_riesgos(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    busqueda: str | None = Query(None, max_length=120),
    estado: str | None = Query(None),
    servicio: str | None = Query(None, max_length=200),
    version_servicio: str | None = Query(None, max_length=100),
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarRiesgos = Depends(caso_listar_riesgos),
) -> RespuestaPaginada[list[RiesgoResource]]:
    resultado = await caso.ejecutar(
        ctx,
        pagina=page,
        tamano=size,
        busqueda=busqueda,
        estado=estado,
        servicio=servicio,
        version_servicio=version_servicio,
    )
    return RespuestaPaginada.ok_paginada(
        [RiesgoResource.desde_dto(x) for x in resultado.datos],
        pagina=resultado.pagina,
        tamano=resultado.tamano,
        total=resultado.total,
        mensaje="Vulnerabilities listed",
    )


@router.get("/{riesgo_id}", response_model=Respuesta[RiesgoDetalleResource])
async def obtener_riesgo(
    riesgo_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerRiesgo = Depends(caso_obtener_riesgo),
) -> Respuesta[RiesgoDetalleResource]:
    resultado = await caso.ejecutar(riesgo_id, ctx)
    return Respuesta.ok(RiesgoDetalleResource.desde_dto(resultado), "Riesgo consultado")


@router.put("/{riesgo_id}", response_model=Respuesta[RiesgoResource])
async def actualizar_riesgo(
    riesgo_id: UUID,
    cmd: GestionRiesgoRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ActualizarRiesgo = Depends(caso_actualizar_riesgo),
) -> Respuesta[RiesgoResource]:
    resultado = await caso.ejecutar(riesgo_id, cmd.a_command(), ctx)
    return Respuesta.ok(RiesgoResource.desde_dto(resultado), "Riesgo actualizado")


@router.post("/{riesgo_id}/seguimientos", response_model=Respuesta[HistorialRiesgoResource])
async def registrar_seguimiento(
    riesgo_id: UUID,
    cmd: SeguimientoRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: RegistrarSeguimiento = Depends(caso_registrar_seguimiento_riesgo),
) -> Respuesta[HistorialRiesgoResource]:
    resultado = await caso.ejecutar(riesgo_id, cmd.a_command(), ctx)
    return Respuesta.ok(HistorialRiesgoResource.desde_dto(resultado), "Seguimiento registrado")
