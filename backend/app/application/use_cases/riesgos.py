"""Casos de uso del portafolio y ciclo de vida de riesgos (HU-13)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from app.application.audit.contexto import AuditContext
from app.application.dto.riesgos import (
    GestionRiesgoCommand,
    HistorialRiesgoDTO,
    PaginaRiesgosDTO,
    PentestCommand,
    PentestDTO,
    ResumenPentestDTO,
    ResumenRiesgosDTO,
    RiesgoDetalleDTO,
    RiesgoDTO,
    SeguimientoCommand,
)
from app.domain.errors import NoEncontradoError, OperacionInvalidaError
from app.domain.ports.notificador import NotificadorCorreo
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
_CORREO_OWNER = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
ESTADOS_INFORME = {
    "abierta": "open",
    "en_remediacion": "in_remediation",
    "pendiente_retest": "pending_retest",
    "pendiente_validacion": "pending_validation",
    "aceptada": "accepted",
    "cerrada": "closed",
}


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
        servicio=documento.get("servicio"),
        version_servicio=documento.get("version_servicio"),
        nombre_evaluacion=documento.get("nombre_evaluacion"),
        owner_defecto_nombre=documento.get("owner_defecto_nombre"),
        owner_defecto_email=documento.get("owner_defecto_email"),
        fecha_vencimiento_pentest=_a_fecha(documento.get("fecha_vencimiento")),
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
    usuario_id = UUID(str(fila["usuario_id"])) if fila.get("usuario_id") else None
    return HistorialRiesgoDTO(
        id=UUID(str(fila["id"])),
        usuario_id=usuario_id,
        usuario_nombre=fila.get("usuario_nombre"),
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
        documento_id: UUID | None = None,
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
            filtros["documentos.servicio"] = f"eq.{servicio_limpio}"
        version_limpia = limpiar_busqueda(version_servicio) if version_servicio else ""
        if version_limpia:
            filtros["documentos.version_servicio"] = f"eq.{version_limpia}"
        if documento_id is not None:
            filtros["documento_id"] = f"eq.{documento_id}"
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
        return RiesgoDetalleDTO(
            _dto(fila, _hoy_utc()),
            [_historial_dto(item) for item in historial],
        )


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
class ActualizarPentest:
    """Actualiza los metadatos editables de un pentest/documento."""

    riesgos: RiesgoRepository

    async def ejecutar(
        self, documento_id: UUID, cmd: PentestCommand, ctx: AuditContext
    ) -> PentestDTO:
        ctx.exige(PERMISO_EDITAR_RIESGOS)
        correo_owner = cmd.owner_defecto_email.strip().lower()
        valores = {
            "servicio": cmd.servicio.strip(),
            "version_servicio": cmd.version_servicio.strip(),
            "nombre_evaluacion": cmd.nombre_evaluacion.strip(),
            "owner_defecto_nombre": cmd.owner_defecto_nombre.strip(),
            "owner_defecto_email": correo_owner,
            "fecha_reporte": cmd.fecha_reporte.isoformat() if cmd.fecha_reporte else None,
            "fecha_vencimiento": (
                cmd.fecha_vencimiento.isoformat() if cmd.fecha_vencimiento else None
            ),
        }
        campos_requeridos = (
            "servicio",
            "version_servicio",
            "nombre_evaluacion",
            "owner_defecto_nombre",
        )
        if any(not valores[campo] for campo in campos_requeridos) or not correo_owner:
            raise OperacionInvalidaError("Service, version, report name and owner are required")
        if _CORREO_OWNER.fullmatch(correo_owner) is None:
            raise OperacionInvalidaError("The owner email address is invalid")
        fila = await self.riesgos.actualizar_pentest(documento_id, valores)
        if fila is None:
            raise NoEncontradoError("The pentest does not exist")
        return PentestDTO(
            documento_id=documento_id,
            servicio=str(fila["servicio"]),
            version_servicio=str(fila["version_servicio"]),
            nombre_evaluacion=str(fila["nombre_evaluacion"]),
            owner_defecto_nombre=str(fila["owner_defecto_nombre"]),
            owner_defecto_email=str(fila["owner_defecto_email"]),
            fecha_reporte=_a_fecha(fila.get("fecha_reporte")),
            fecha_vencimiento=_a_fecha(fila.get("fecha_vencimiento")),
        )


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
class SeguimientoPentestResultado:
    seguimiento_id: UUID
    correo_estado: str


@dataclass(frozen=True)
class RegistrarSeguimientoPentest:
    """Guarda un seguimiento append-only asociado a varias vulnerabilidades."""

    riesgos: RiesgoRepository
    notificador: NotificadorCorreo

    async def ejecutar(
        self,
        documento_id: UUID,
        riesgo_ids: list[UUID],
        nota: str,
        destinatarios: list[str],
        ctx: AuditContext,
    ) -> SeguimientoPentestResultado:
        ctx.exige(PERMISO_EDITAR_RIESGOS)
        nota_limpia = nota.strip()
        if not nota_limpia or len(nota_limpia) > 10000:
            raise OperacionInvalidaError(
                "The follow-up note is required and cannot exceed 10,000 characters"
            )
        if not riesgo_ids or len(set(riesgo_ids)) != len(riesgo_ids):
            raise OperacionInvalidaError("Select one or more distinct vulnerabilities")
        correos = [correo.strip().lower() for correo in destinatarios]
        if any(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", correo) is None for correo in correos):
            raise OperacionInvalidaError("Each recipient must be a valid email address")
        datos = await self.riesgos.datos_seguimiento_pentest(documento_id, riesgo_ids)
        if len(datos["riesgos"]) != len(riesgo_ids):
            raise NoEncontradoError("The selected vulnerabilities do not belong to this pentest")
        seguimiento_id = await self.riesgos.registrar_seguimiento_pentest(
            documento_id, riesgo_ids, nota_limpia, correos
        )
        if not correos:
            return SeguimientoPentestResultado(seguimiento_id, "no_solicitado")

        documento = datos["documento"]
        nombre = str(documento.get("nombre_evaluacion") or "Pentest report")
        asunto = f"Follow-up - {nombre}"
        try:
            await self.notificador.enviar_mensaje(correos, asunto, nota_limpia)
            estado = "enviado"
        except Exception:
            estado = "error"
        await self.riesgos.actualizar_estado_correo_seguimiento(seguimiento_id, estado)
        return SeguimientoPentestResultado(seguimiento_id, estado)


@dataclass(frozen=True)
class ListarSeguimientosPentest:
    riesgos: RiesgoRepository

    async def ejecutar(self, documento_id: UUID | None, ctx: AuditContext) -> list[dict[str, Any]]:
        ctx.exige(PERMISO_VER_DOCUMENTOS)
        return await self.riesgos.listar_seguimientos_pentest(documento_id)


@dataclass(frozen=True)
class RegistrarRespuestaRiesgo:
    riesgos: RiesgoRepository

    async def ejecutar(
        self,
        riesgo_id: UUID,
        ruta: str,
        nombre: str,
        tamano: int,
        ctx: AuditContext,
    ) -> UUID:
        ctx.exige(PERMISO_EDITAR_RIESGOS)
        if not nombre.strip() or len(nombre.strip()) > 255:
            raise OperacionInvalidaError("The PDF file name is invalid")
        if not 1 <= tamano <= 50 * 1024 * 1024:
            raise OperacionInvalidaError("The PDF must be 50 MB or smaller")
        if not ruta.startswith(f"{ctx.usuario_id}/{riesgo_id}/") or not ruta.endswith(".pdf"):
            raise OperacionInvalidaError("The private response file path is invalid")
        return await self.riesgos.registrar_respuesta_riesgo(
            riesgo_id, ruta, nombre.strip(), tamano
        )


@dataclass(frozen=True)
class ListarRespuestasRiesgo:
    riesgos: RiesgoRepository

    async def ejecutar(self, riesgo_id: UUID, ctx: AuditContext) -> list[dict[str, Any]]:
        ctx.exige(PERMISO_VER_DOCUMENTOS)
        riesgo = await self.riesgos.obtener(riesgo_id)
        if riesgo is None:
            raise NoEncontradoError("The vulnerability does not exist")
        return await self.riesgos.listar_respuestas_riesgo(riesgo_id)


@dataclass(frozen=True)
class ListarRespuestasPentest:
    riesgos: RiesgoRepository

    async def ejecutar(self, documento_id: UUID, ctx: AuditContext) -> list[dict[str, Any]]:
        ctx.exige(PERMISO_VER_DOCUMENTOS)
        return await self.riesgos.listar_respuestas_pentest(documento_id)


@dataclass(frozen=True)
class RegistrarArchivoRespuestaPentest:
    riesgos: RiesgoRepository

    async def ejecutar(
        self,
        documento_id: UUID,
        ruta: str,
        nombre: str,
        tamano: int,
        ctx: AuditContext,
    ) -> UUID:
        ctx.exige(PERMISO_EDITAR_RIESGOS)
        if not nombre.strip() or len(nombre.strip()) > 255:
            raise OperacionInvalidaError("The PDF file name is invalid")
        if not 1 <= tamano <= 50 * 1024 * 1024:
            raise OperacionInvalidaError("The PDF must be 50 MB or smaller")
        if not ruta.startswith(f"{ctx.usuario_id}/pentest/{documento_id}/") or not ruta.endswith(
            ".pdf"
        ):
            raise OperacionInvalidaError("The private response file path is invalid")
        return await self.riesgos.registrar_archivo_respuesta_pentest(
            documento_id, ruta, nombre.strip(), tamano
        )


@dataclass(frozen=True)
class ListarArchivosRespuestaPentest:
    riesgos: RiesgoRepository

    async def ejecutar(self, documento_id: UUID, ctx: AuditContext) -> list[dict[str, Any]]:
        ctx.exige(PERMISO_VER_DOCUMENTOS)
        return await self.riesgos.listar_archivos_respuesta_pentest(documento_id)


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
            por_pentest=_resumen_pentests(filas),
        )


def _resumen_pentests(filas: list[dict[str, Any]]) -> list[ResumenPentestDTO]:
    grupos: dict[str, dict[str, Any]] = {}
    for fila in filas:
        documento = fila.get("documentos") or {}
        if isinstance(documento, list):
            documento = documento[0] if documento else {}
        documento_id = str(fila["documento_id"])
        grupo = grupos.setdefault(
            documento_id,
            {
                "documento": documento,
                "total": 0,
                "por_estado": dict.fromkeys(ESTADOS_RIESGO, 0),
            },
        )
        grupo["total"] += 1
        estado = str(fila.get("estado", "abierta"))
        if estado in grupo["por_estado"]:
            grupo["por_estado"][estado] += 1

    resultado = []
    for documento_id, grupo in grupos.items():
        documento = grupo["documento"]
        resultado.append(
            ResumenPentestDTO(
                documento_id=UUID(documento_id),
                servicio=documento.get("servicio"),
                version_servicio=documento.get("version_servicio"),
                nombre_evaluacion=str(
                    documento.get("nombre_evaluacion")
                    or documento.get("nombre_archivo")
                    or "Report"
                ),
                documento_nombre=str(documento.get("nombre_archivo") or "Document"),
                owner=documento.get("owner_defecto_nombre"),
                fecha_vencimiento=_a_fecha(documento.get("fecha_vencimiento")),
                total_vulnerabilidades=grupo["total"],
                por_estado=grupo["por_estado"],
            )
        )
    return sorted(
        resultado,
        key=lambda item: (
            (item.servicio or "").casefold(),
            (item.version_servicio or "").casefold(),
            item.nombre_evaluacion.casefold(),
        ),
    )


@dataclass(frozen=True)
class GenerarInformeRiesgos:
    riesgos: RiesgoRepository

    async def ejecutar(self, tipo: str, ctx: AuditContext) -> list[dict[str, Any]]:
        ctx.exige(PERMISO_VER_DOCUMENTOS)
        filas = await self.riesgos.listar_todos({"detectado_en_analisis": "eq.true"})
        hoy = _hoy_utc()
        if tipo == "general":
            return [
                {
                    "service": pentest.servicio or "",
                    "service_version": pentest.version_servicio or "",
                    "report": pentest.nombre_evaluacion,
                    "document": pentest.documento_nombre,
                    "owner": pentest.owner or "",
                    "expiration_date": (
                        pentest.fecha_vencimiento.isoformat() if pentest.fecha_vencimiento else ""
                    ),
                    "vulnerabilities": pentest.total_vulnerabilidades,
                    **{
                        f"status_{ESTADOS_INFORME[estado]}": cantidad
                        for estado, cantidad in pentest.por_estado.items()
                    },
                }
                for pentest in _resumen_pentests(filas)
            ]
        return [
            _informe_detallado(fila, hoy)
            for fila in sorted(
                filas,
                key=lambda item: (
                    str(item.get("documento_id") or ""),
                    str(item.get("titulo") or "").casefold(),
                ),
            )
        ]


def _informe_detallado(fila: dict[str, Any], hoy: date) -> dict[str, Any]:
    dto = _dto(fila, hoy)
    codigo = dto.datos.get("codigo")
    identificador = str(codigo).strip() if isinstance(codigo, str) and codigo.strip() else ""
    decision = {"aceptacion": "Risk acceptance", "excepcion": "Exception"}.get(
        dto.decision or "", ""
    )
    return {
        "service": dto.servicio or "",
        "service_version": dto.version_servicio or "",
        "report": dto.nombre_evaluacion or dto.documento_nombre,
        "document": dto.documento_nombre,
        "owner": dto.owner_defecto_nombre or "",
        "expiration_date": dto.fecha_vencimiento_pentest.isoformat()
        if dto.fecha_vencimiento_pentest
        else "",
        "vulnerability": identificador,
        "title": dto.titulo,
        "description": dto.descripcion or "",
        "status": ESTADOS_INFORME.get(dto.estado, dto.estado),
        "responsible": dto.responsable or "",
        "target_date": dto.fecha_objetivo.isoformat() if dto.fecha_objetivo else "",
        "decision": decision,
        "decision_expiry": dto.decision_fecha.isoformat() if dto.decision_fecha else "",
        # XLSX readers localize boolean display (e.g. FALSO in Spanish Excel).
        # Explicit English values keep the exported report language stable.
        "overdue": "Yes" if dto.vencido else "No",
        "score": dto.datos.get("puntaje", dto.datos.get("score", "")),
        "severity": dto.datos.get("severidad", dto.datos.get("severity", "")),
        "recommendation": dto.datos.get("recomendacion", dto.datos.get("recommendation", "")),
        "evidence_pages": (dto.evidencia or {}).get("paginas", []),
        "evidence_quote": (dto.evidencia or {}).get("cita", ""),
    }
