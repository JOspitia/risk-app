"""Reglas puras del ciclo de vida del riesgo (HU-13)."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

ESTADOS_RIESGO = (
    "abierta",
    "en_remediacion",
    "pendiente_retest",
    "pendiente_validacion",
    "aceptada",
    "cerrada",
)
DECISIONES_RIESGO = ("aceptacion", "excepcion")


def limpiar_busqueda(texto: str) -> str:
    """Acota la busqueda para que no introduzca sintaxis de filtros PostgREST."""
    return re.sub(r"[^\w@.+ -]", "", texto, flags=re.UNICODE).strip()


def fecha_de(valor: Any) -> date | None:
    """Normaliza valores ISO recibidos desde PostgREST o DTOs."""
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, str) and valor:
        try:
            return date.fromisoformat(valor[:10])
        except ValueError:
            return None
    return None


def esta_vencido(riesgo: dict[str, Any], hoy: date) -> bool:
    """La fecha objetivo pasada vence todo riesgo no cerrado."""
    objetivo = fecha_de(riesgo.get("fecha_objetivo"))
    return riesgo.get("estado") != "cerrada" and objetivo is not None and objetivo < hoy


def aceptacion_vigente(riesgo: dict[str, Any], hoy: date) -> bool:
    """Una aceptacion/excepcion cubre hasta su fecha inclusive."""
    vencimiento = fecha_de(riesgo.get("decision_fecha")) or fecha_de(riesgo.get("fecha_objetivo"))
    return (
        riesgo.get("estado") == "aceptada"
        and riesgo.get("decision") in DECISIONES_RIESGO
        and vencimiento is not None
        and vencimiento >= hoy
    )


def tiene_seguimiento_este_mes(historial: list[dict[str, Any]], hoy: date) -> bool:
    """Un seguimiento creado en el mes calendario actual cubre el mes."""
    for entrada in historial:
        fecha = entrada.get("creado_en")
        if isinstance(fecha, str):
            try:
                fecha = datetime.fromisoformat(fecha.replace("Z", "+00:00")).date()
            except ValueError:
                continue
        elif isinstance(fecha, datetime):
            fecha = fecha.date()
        if (
            isinstance(fecha, date)
            and (fecha.year, fecha.month) == (hoy.year, hoy.month)
            and entrada.get("tipo") == "seguimiento"
        ):
            return True
    return False


def necesita_seguimiento(
    riesgo: dict[str, Any], historial: list[dict[str, Any]], hoy: date
) -> bool:
    """Abierto, sin aceptacion vigente y sin seguimiento este mes."""
    return (
        riesgo.get("estado") != "cerrada"
        and not aceptacion_vigente(riesgo, hoy)
        and not tiene_seguimiento_este_mes(historial, hoy)
    )


def validar_gestion(
    *, estado: str, decision: str | None, decision_fecha: date | None, nota_cierre: str | None
) -> None:
    """Rechaza estados no admitidos y cierres/aceptaciones incompletos."""
    from app.domain.errors import OperacionInvalidaError

    if estado not in ESTADOS_RIESGO:
        raise OperacionInvalidaError("The vulnerability status is invalid")
    if estado == "cerrada" and not (nota_cierre or "").strip():
        raise OperacionInvalidaError("Enter a closure validation note")
    if estado == "aceptada" and (decision not in DECISIONES_RIESGO or decision_fecha is None):
        raise OperacionInvalidaError("An acceptance requires a decision type and expiry date")
