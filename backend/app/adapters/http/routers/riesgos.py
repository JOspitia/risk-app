"""Endpoints del portafolio y ciclo de vida de riesgos (HU-13)."""

from __future__ import annotations

import csv
import io
import json
from uuid import UUID

import xlsxwriter  # type: ignore[import-untyped]
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.adapters.http.deps import (
    caso_actualizar_pentest,
    caso_actualizar_riesgo,
    caso_generar_informe_riesgos,
    caso_listar_aceptaciones_riesgo,
    caso_listar_archivos_respuesta_pentest,
    caso_listar_respuestas_pentest,
    caso_listar_respuestas_riesgo,
    caso_listar_riesgos,
    caso_listar_seguimientos_pentest,
    caso_listar_seguimientos_riesgo,
    caso_obtener_riesgo,
    caso_registrar_archivo_respuesta_pentest,
    caso_registrar_respuesta_riesgo,
    caso_registrar_seguimiento_pentest,
    caso_registrar_seguimiento_riesgo,
    caso_resumen_riesgos,
    contexto_auditoria,
    requiere_perfil,
)
from app.adapters.http.responses import Respuesta, RespuestaPaginada
from app.adapters.http.schemas.riesgos import (
    ActualizarPentestRequest,
    GestionRiesgoRequest,
    HistorialRiesgoResource,
    PentestResource,
    RegistrarRespuestaRiesgoRequest,
    RespuestaPentestResource,
    RespuestaRiesgoResource,
    ResumenRiesgosResource,
    RiesgoDetalleResource,
    RiesgoResource,
    SeguimientoPentestListadoResource,
    SeguimientoPentestRequest,
    SeguimientoPentestResource,
    SeguimientoRequest,
    VulnerabilidadSeguimientoResource,
)
from app.application.audit.contexto import AuditContext
from app.application.dto.perfil import PerfilDTO
from app.application.use_cases.riesgos import (
    ActualizarPentest,
    ActualizarRiesgo,
    GenerarInformeRiesgos,
    ListarAceptaciones,
    ListarArchivosRespuestaPentest,
    ListarRespuestasPentest,
    ListarRespuestasRiesgo,
    ListarRiesgos,
    ListarSeguimientos,
    ListarSeguimientosPentest,
    ObtenerResumenRiesgos,
    ObtenerRiesgo,
    RegistrarArchivoRespuestaPentest,
    RegistrarRespuestaRiesgo,
    RegistrarSeguimiento,
    RegistrarSeguimientoPentest,
)

router = APIRouter(prefix="/api/v1/riesgos", tags=["riesgos"])


@router.get("/reportes", response_class=Response)
async def generar_informe_riesgos(
    tipo: str = Query("general", pattern="^(general|detallado)$"),
    formato: str = Query("xlsx", pattern="^(xlsx|json|csv)$"),
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: GenerarInformeRiesgos = Depends(caso_generar_informe_riesgos),
) -> Response:
    filas = await caso.ejecutar(tipo, ctx)
    if formato == "json":
        contenido = json.dumps(filas, ensure_ascii=False, default=str, indent=2).encode("utf-8")
        media_type = "application/json; charset=utf-8"
    elif formato == "csv":
        texto = io.StringIO(newline="")
        campos = list(filas[0]) if filas else _campos_informe(tipo)
        escritor = csv.DictWriter(texto, fieldnames=campos, extrasaction="ignore")
        escritor.writeheader()
        for fila in filas:
            escritor.writerow({campo: _valor_csv(fila.get(campo, "")) for campo in campos})
        contenido = texto.getvalue().encode("utf-8-sig")
        media_type = "text/csv; charset=utf-8"
    else:
        salida = io.BytesIO()
        libro = xlsxwriter.Workbook(
            salida,
            {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False},
        )
        hoja = libro.add_worksheet("Pentests" if tipo == "general" else "Vulnerabilities")
        campos = list(filas[0]) if filas else _campos_informe(tipo)
        encabezado = libro.add_format({"bold": True, "bg_color": "#E8EEF5", "text_wrap": True})
        for columna, campo in enumerate(campos):
            hoja.write(0, columna, campo.replace("_", " ").title(), encabezado)
        for indice, fila in enumerate(filas, start=1):
            for columna, campo in enumerate(campos):
                valor = fila.get(campo, "")
                if isinstance(valor, (dict, list)):
                    valor = json.dumps(valor, ensure_ascii=False, default=str)
                hoja.write(indice, columna, valor)
        hoja.freeze_panes(1, 0)
        hoja.autofilter(0, 0, max(len(filas), 1), len(campos) - 1)
        libro.close()
        contenido = salida.getvalue()
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    nombre = _nombre_archivo_informe(tipo, formato)
    return Response(
        content=contenido,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


def _nombre_archivo_informe(tipo: str, formato: str) -> str:
    tipo_nombre = "detailed" if tipo == "detallado" else "general"
    extension = "xlsx" if formato == "xlsx" else formato
    return f"vulnerability-report-{tipo_nombre}.{extension}"


def _valor_csv(valor: object) -> str | int | float | bool:
    if isinstance(valor, (int, float, bool)):
        return valor
    texto = (
        json.dumps(valor, ensure_ascii=False, default=str)
        if isinstance(valor, (dict, list))
        else str(valor)
    )
    if texto.startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        return f"'{texto}"
    return texto


def _campos_informe(tipo: str) -> list[str]:
    if tipo == "general":
        return [
            "service",
            "service_version",
            "report",
            "document",
            "owner",
            "expiration_date",
            "vulnerabilities",
            "status_open",
            "status_in_remediation",
            "status_pending_retest",
            "status_pending_validation",
            "status_accepted",
            "status_closed",
        ]
    return [
        "service",
        "service_version",
        "report",
        "document",
        "owner",
        "expiration_date",
        "vulnerability",
        "title",
        "description",
        "status",
        "responsible",
        "target_date",
        "decision",
        "decision_expiry",
        "overdue",
        "score",
        "severity",
        "recommendation",
        "evidence_pages",
        "evidence_quote",
    ]


@router.get(
    "/pentest/{documento_id}/respuestas",
    response_model=Respuesta[list[RespuestaPentestResource]],
)
async def listar_respuestas_pentest(
    documento_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarRespuestasPentest = Depends(caso_listar_respuestas_pentest),
) -> Respuesta[list[RespuestaPentestResource]]:
    filas = await caso.ejecutar(documento_id, ctx)
    recursos = []
    for fila in filas:
        riesgo = fila.get("riesgos") or {}
        if isinstance(riesgo, list):
            riesgo = riesgo[0] if riesgo else {}
        recursos.append(
            RespuestaPentestResource(
                id=fila["id"],
                nombre_archivo=fila["nombre_archivo"],
                ruta_archivo=fila["ruta_archivo"],
                tamano_bytes=fila["tamano_bytes"],
                creado_en=fila["creado_en"],
                riesgo_id=riesgo["id"],
                clave=_clave_visible(riesgo),
                titulo=riesgo["titulo"],
            )
        )
    return Respuesta.ok(recursos, "Pentest response files listed")


@router.get(
    "/pentest/{documento_id}/archivos-respuesta",
    response_model=Respuesta[list[RespuestaRiesgoResource]],
)
async def listar_archivos_respuesta_pentest(
    documento_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarArchivosRespuestaPentest = Depends(caso_listar_archivos_respuesta_pentest),
) -> Respuesta[list[RespuestaRiesgoResource]]:
    filas = await caso.ejecutar(documento_id, ctx)
    return Respuesta.ok(
        [RespuestaRiesgoResource(**fila) for fila in filas], "Pentest response files listed"
    )


@router.post(
    "/pentest/{documento_id}/archivos-respuesta",
    response_model=Respuesta[dict[str, UUID]],
)
async def registrar_archivo_respuesta_pentest(
    documento_id: UUID,
    cmd: RegistrarRespuestaRiesgoRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: RegistrarArchivoRespuestaPentest = Depends(caso_registrar_archivo_respuesta_pentest),
) -> Respuesta[dict[str, UUID]]:
    respuesta_id = await caso.ejecutar(
        documento_id, cmd.ruta_archivo, cmd.nombre_archivo, cmd.tamano_bytes, ctx
    )
    return Respuesta.ok({"id": respuesta_id}, "Pentest response file registered")


@router.get("/{riesgo_id}/respuestas", response_model=Respuesta[list[RespuestaRiesgoResource]])
async def listar_respuestas_riesgo(
    riesgo_id: UUID,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarRespuestasRiesgo = Depends(caso_listar_respuestas_riesgo),
) -> Respuesta[list[RespuestaRiesgoResource]]:
    filas = await caso.ejecutar(riesgo_id, ctx)
    return Respuesta.ok(
        [RespuestaRiesgoResource(**fila) for fila in filas], "Vulnerability response files listed"
    )


@router.post("/{riesgo_id}/respuestas", response_model=Respuesta[dict[str, UUID]])
async def registrar_respuesta_riesgo(
    riesgo_id: UUID,
    cmd: RegistrarRespuestaRiesgoRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: RegistrarRespuestaRiesgo = Depends(caso_registrar_respuesta_riesgo),
) -> Respuesta[dict[str, UUID]]:
    respuesta_id = await caso.ejecutar(
        riesgo_id, cmd.ruta_archivo, cmd.nombre_archivo, cmd.tamano_bytes, ctx
    )
    return Respuesta.ok({"id": respuesta_id}, "Vulnerability response file registered")


@router.get(
    "/seguimientos/pentest",
    response_model=Respuesta[list[SeguimientoPentestListadoResource]],
)
async def listar_seguimientos_pentest(
    documento_id: UUID | None = Query(None),
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ListarSeguimientosPentest = Depends(caso_listar_seguimientos_pentest),
) -> Respuesta[list[SeguimientoPentestListadoResource]]:
    filas = await caso.ejecutar(documento_id, ctx)
    recursos = []
    for fila in filas:
        vulnerabilidades = []
        for relacion in fila.get("seguimiento_pentest_riesgos") or []:
            riesgo = relacion.get("riesgos") or {}
            if isinstance(riesgo, list):
                riesgo = riesgo[0] if riesgo else {}
            vulnerabilidades.append(
                VulnerabilidadSeguimientoResource(
                    riesgo_id=UUID(str(relacion["riesgo_id"])),
                    clave=_clave_visible(riesgo),
                    titulo=str(riesgo.get("titulo") or ""),
                )
            )
        documento = fila.get("documentos") or {}
        if isinstance(documento, list):
            documento = documento[0] if documento else {}
        recursos.append(
            SeguimientoPentestListadoResource(
                id=UUID(str(fila["id"])),
                documento_id=UUID(str(fila["documento_id"])),
                usuario_id=UUID(str(fila["usuario_id"])) if fila.get("usuario_id") else None,
                servicio=documento.get("servicio"),
                version_servicio=documento.get("version_servicio"),
                nombre_evaluacion=documento.get("nombre_evaluacion"),
                documento_nombre=str(documento.get("nombre_archivo") or "Document"),
                nota=str(fila["nota"]),
                destinatarios=list(fila.get("destinatarios") or []),
                correo_estado=str(fila["correo_estado"]),
                creado_en=fila["creado_en"],
                vulnerabilidades=vulnerabilidades,
            )
        )
    return Respuesta.ok(recursos, "Pentest follow-ups listed")


def _clave_visible(riesgo: dict[str, object]) -> str:
    datos = riesgo.get("datos")
    if isinstance(datos, dict):
        codigo = datos.get("codigo")
        if isinstance(codigo, str) and codigo.strip():
            return codigo
    clave = str(riesgo.get("clave") or "")
    if len(clave) == 36 and clave.count("-") == 4:
        return "Finding"
    return clave or str(riesgo.get("titulo") or "Finding")


@router.post("/seguimientos/pentest", response_model=Respuesta[SeguimientoPentestResource])
async def registrar_seguimiento_pentest(
    cmd: SeguimientoPentestRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: RegistrarSeguimientoPentest = Depends(caso_registrar_seguimiento_pentest),
) -> Respuesta[SeguimientoPentestResource]:
    resultado = await caso.ejecutar(
        cmd.documento_id, cmd.riesgo_ids, cmd.nota, cmd.destinatarios, ctx
    )
    return Respuesta.ok(
        SeguimientoPentestResource(
            seguimiento_id=resultado.seguimiento_id, correo_estado=resultado.correo_estado
        ),
        "Pentest follow-up saved",
    )


@router.get("/resumen", response_model=Respuesta[ResumenRiesgosResource])
async def resumen_riesgos(
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ObtenerResumenRiesgos = Depends(caso_resumen_riesgos),
) -> Respuesta[ResumenRiesgosResource]:
    resultado = await caso.ejecutar(ctx)
    return Respuesta.ok(ResumenRiesgosResource.desde_dto(resultado), "Risk summary")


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


@router.put("/pentest/{documento_id}", response_model=Respuesta[PentestResource])
async def actualizar_pentest(
    documento_id: UUID,
    cmd: ActualizarPentestRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ActualizarPentest = Depends(caso_actualizar_pentest),
) -> Respuesta[PentestResource]:
    resultado = await caso.ejecutar(documento_id, cmd.a_command(), ctx)
    return Respuesta.ok(PentestResource.desde_dto(resultado), "Pentest details updated")


@router.get("", response_model=RespuestaPaginada[list[RiesgoResource]])
async def listar_riesgos(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    busqueda: str | None = Query(None, max_length=120),
    estado: str | None = Query(None),
    servicio: str | None = Query(None, max_length=200),
    version_servicio: str | None = Query(None, max_length=100),
    documento_id: UUID | None = Query(None),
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
        documento_id=documento_id,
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
    return Respuesta.ok(RiesgoDetalleResource.desde_dto(resultado), "Risk consulted")


@router.put("/{riesgo_id}", response_model=Respuesta[RiesgoResource])
async def actualizar_riesgo(
    riesgo_id: UUID,
    cmd: GestionRiesgoRequest,
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: ActualizarRiesgo = Depends(caso_actualizar_riesgo),
) -> Respuesta[RiesgoResource]:
    resultado = await caso.ejecutar(riesgo_id, cmd.a_command(), ctx)
    return Respuesta.ok(RiesgoResource.desde_dto(resultado), "Risk updated")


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
