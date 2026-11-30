"""Casos de uso del portafolio y ciclo de vida de riesgos (HU-13)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from app.application.audit.contexto import AuditContext
from app.application.dto.riesgos import (
    GestionRiesgoCommand,
    HistorialRiesgoDTO,
    PaginaRiesgosDTO,
    ResumenRiesgosDTO,
    RiesgoDetalleDTO,
    RiesgoDTO,
    SeguimientoCommand,
)
from app.domain.errors import NoEncontradoError, OperacionInvalidaError
from app.domain.ports.riesgos import RiesgoRepository
from app.domain.services.reglas_riesgo import (
    ESTADOS_RIESGO,
    aceptacion_vigente,
    esta_vencido,
    fecha_de,
    limpiar_busqueda,
    necesita_seguimiento,
    validar_gestion,
)

PERMISO_VER_DOCUMENTOS = "documentos.ver"
PERMISO_EDITAR_RIESGOS = "riesgos.editar"


def _a_fecha(valor: Any) -> date | None:
    return fecha_de(valor)


def _a_datetime(valor: Any) -> datetime:
    if isinstance(valor, datetime):
        return valor
    if isinstance(valor, str):
        return datetime.fromisoformat(valor.replace("Z", "+00:00"))
    return datetime.min.replace(tzinfo=UTC)


def _hoy_utc() -> date:
    return datetime.now(UTC).date()


def _inicio_mes(hoy: date) -> str:
    return date(hoy.year, hoy.month, 1).isoformat()


def _dto(fila: dict[str, Any], hoy: date) -> RiesgoDTO:
    documento = fila.get("documentos") or {}
    if isinstance(documento, list):
        documento = documento[0] if documento else {}
    return RiesgoDTO(
        id=UUID(str(fila["id"])),
        documento_id=UUID(str(fila["documento_id"])),
        documento_nombre=str(documento.get("nombre_archivo") or "Documento"),
        analisis_id=UUID(str(fila["analisis_id"])) if fila.get("analisis_id") else None,
        clave=str(fila["clave"]),
        titulo=str(fila["titulo"]),
        descripcion=fila.get("descripcion"),
        confianza=fila.get("confianza"),
        evidencia=fila.get("evidencia"),
        datos=fila.get("datos") or {},
        detectado_en_analisis=bool(fila.get("detectado_en_analisis", True)),
        estado=str(fila.get("estado", "abierta")),
        responsable=fila.get("responsable"),
        fecha_objetivo=_a_fecha(fila.get("fecha_objetivo")),
        decision=fila.get("decision"),
        decision_fecha=_a_fecha(fila.get("decision_fecha")),
        notas=fila.get("notas"),
        vencido=esta_vencido(fila, hoy),
        creado_en=_a_datetime(fila.get("creado_en")),
        actualizado_en=_a_datetime(fila.get("actualizado_en")),
    )


def _historial_dto(fila: dict[str, Any]) -> HistorialRiesgoDTO:
    return HistorialRiesgoDTO(
        id=UUID(str(fila["id"])),
        usuario_id=UUID(str(fila["usuario_id"])) if fila.get("usuario_id") else None,
        tipo=str(fila["tipo"]),
        nota=fila.get("nota"),
        estado_anterior=fila.get("estado_anterior"),
        estado_nuevo=fila.get("estado_nuevo"),
        creado_en=_a_datetime(fila.get("creado_en")),
    )


@dataclass(frozen=True)
class ListarRiesgos:
    riesgos: RiesgoRepository

    async def ejecutar(
        self,
        ctx: AuditContext,
        *,
        pagina: int = 1,
        tamano: int = 20,
        busqueda: str | None = None,
        estado: str | None = None,
        servicio: str | None = None,
        version_servicio: str | None = None,
    ) -> PaginaRiesgosDTO:
        ctx.exige(PERMISO_VER_DOCUMENTOS)
        if estado and estado not in ESTADOS_RIESGO:
            raise OperacionInvalidaError("The status filter is invalid")
        page = max(1, pagina)
        size = min(100, max(1, tamano))
        filtros: dict[str, str] = {}
        if estado:
            filtros["estado"] = f"eq.{estado}"
        if busqueda and busqueda.strip():
            texto = limpiar_busqueda(busqueda)
            if texto:
                filtros["or"] = (
                    f"(clave.ilike.*{texto}*,titulo.ilike.*{texto}*,responsable.ilike.*{texto}*,"
                    f"datos->>codigo.ilike.*{texto}*)"
                )
        servicio_limpio = limpiar_busqueda(servicio) if servicio else ""
        if servicio_limpio:
            filtros["datos->>servicio"] = f"eq.{servicio_limpio}"
        version_limpia = limpiar_busqueda(version_servicio) if version_servicio else ""
        if version_limpia:
            filtros["datos->>version_servicio"] = f"eq.{version_limpia}"
        filas, total = await self.riesgos.listar(filtros, page, size)
        hoy = _hoy_utc()
        return PaginaRiesgosDTO([_dto(fila, hoy) for fila in filas], page, size, total)


@dataclass(frozen=True)
class ObtenerRiesgo:
    riesgos: RiesgoRepository

    async def ejecutar(self, riesgo_id: UUID, ctx: AuditContext) -> RiesgoDetalleDTO:
        ctx.exige(PERMISO_VER_DOCUMENTOS)
        fila = await self.riesgos.obtener(riesgo_id)
        if fila is None:
            raise NoEncontradoError("The vulnerability does not exist")
        historial = await self.riesgos.historial(riesgo_id)
        return RiesgoDetalleDTO(_dto(fila, _hoy_utc()), [_historial_dto(x) for x in historial])


@dataclass(frozen=True)
class ActualizarRiesgo:
    riesgos: RiesgoRepository

    async def ejecutar(
        self, riesgo_id: UUID, cmd: GestionRiesgoCommand, ctx: AuditContext
    ) -> RiesgoDTO:
        ctx.exige(PERMISO_EDITAR_RIESGOS)
        validar_gestion(
            estado=cmd.estado,
            decision=cmd.decision,
            decision_fecha=cmd.decision_fecha,
            nota_cierre=cmd.nota_historial or cmd.notas,
        )
        if ctx.usuario_id is None:
            raise NoEncontradoError("The vulnerability does not exist")
        fila = await self.riesgos.actualizar(
            riesgo_id,
            {
                "estado": cmd.estado,
                "responsable": cmd.responsable,
                "fecha_objetivo": cmd.fecha_objetivo.isoformat() if cmd.fecha_objetivo else None,
                "decision": cmd.decision,
                "decision_fecha": cmd.decision_fecha.isoformat() if cmd.decision_fecha else None,
                "notas": cmd.notas,
                "nota_historial": cmd.nota_historial,
            },
            ctx.usuario_id,
        )
        return _dto(fila, _hoy_utc())


@dataclass(frozen=True)
class RegistrarSeguimiento:
    riesgos: RiesgoRepository

    async def ejecutar(
        self, riesgo_id: UUID, cmd: SeguimientoCommand, ctx: AuditContext
    ) -> HistorialRiesgoDTO:
        ctx.exige(PERMISO_EDITAR_RIESGOS)
        nota = cmd.nota.strip()
        if not nota:
            raise OperacionInvalidaError("A follow-up requires a note")
        if ctx.usuario_id is None:
            raise NoEncontradoError("The vulnerability does not exist")
        fila = await self.riesgos.registrar_seguimiento(riesgo_id, nota, ctx.usuario_id)
        return _historial_dto(fila)


@dataclass(frozen=True)
class ListarSeguimientos:
    riesgos: RiesgoRepository

    async def ejecutar(self, ctx: AuditContext) -> list[RiesgoDTO]:
        ctx.exige(PERMISO_VER_DOCUMENTOS)
        filas = await self.riesgos.listar_todos({"estado": "neq.cerrada"})
        hoy = _hoy_utc()
        ids = [UUID(str(f["id"])) for f in filas]
        historiales = await self.riesgos.seguimientos_desde(ids, _inicio_mes(hoy))
        pendientes = [
            f
            for f in filas
            if necesita_seguimiento(f, historiales.get(UUID(str(f["id"])), []), hoy)
        ]
        pendientes.sort(
            key=lambda f: (not esta_vencido(f, hoy), f.get("fecha_objetivo") or "9999-12-31")
        )
        return [_dto(f, hoy) for f in pendientes]


@dataclass(frozen=True)
class ListarAceptaciones:
    riesgos: RiesgoRepository

    async def ejecutar(self, ctx: AuditContext) -> list[RiesgoDTO]:
        ctx.exige(PERMISO_VER_DOCUMENTOS)
        filas = await self.riesgos.listar_todos(
            {"estado": "eq.aceptada", "decision": "not.is.null"}
        )
        hoy = _hoy_utc()
        return [_dto(f, hoy) for f in filas if f.get("decision")]


@dataclass(frozen=True)
class ObtenerResumenRiesgos:
    riesgos: RiesgoRepository

    async def ejecutar(self, ctx: AuditContext) -> ResumenRiesgosDTO:
        ctx.exige(PERMISO_VER_DOCUMENTOS)
        filas = await self.riesgos.listar_todos({})
        hoy = _hoy_utc()
        ids = [UUID(str(f["id"])) for f in filas]
        historiales = await self.riesgos.seguimientos_desde(ids, _inicio_mes(hoy))
        abiertos = [f for f in filas if f.get("estado") != "cerrada"]
        vencidos = [f for f in filas if esta_vencido(f, hoy)]
        aceptaciones = [f for f in filas if aceptacion_vigente(f, hoy)]
        pendientes = [
            f
            for f in abiertos
            if necesita_seguimiento(f, historiales.get(UUID(str(f["id"])), []), hoy)
        ]
        pendientes.sort(
            key=lambda f: (not esta_vencido(f, hoy), f.get("fecha_objetivo") or "9999-12-31")
        )
        conteo = dict.fromkeys(ESTADOS_RIESGO, 0)
        for fila in filas:
            if fila.get("estado") in conteo:
                conteo[fila["estado"]] += 1
        atencion_ids = {UUID(str(fila["id"])) for fila in pendientes} | {
            UUID(str(fila["id"])) for fila in vencidos
        }
        atencion = [fila for fila in filas if UUID(str(fila["id"])) in atencion_ids]
        atencion.sort(
            key=lambda f: (
                not esta_vencido(f, hoy),
                f.get("fecha_objetivo") or "9999-12-31",
            )
        )
        return ResumenRiesgosDTO(
            abiertos=len(abiertos),
            vencidos=len(vencidos),
            seguimientos_pendientes=len(pendientes),
            aceptaciones_vigentes=len(aceptaciones),
            requieren_atencion=[_dto(f, hoy) for f in atencion[:5]],
            por_estado=conteo,
        )
