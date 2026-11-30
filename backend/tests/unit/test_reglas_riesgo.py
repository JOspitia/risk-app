from datetime import date

from app.domain.services.reglas_riesgo import (
    aceptacion_vigente,
    esta_vencido,
    necesita_seguimiento,
    tiene_seguimiento_este_mes,
    validar_gestion,
)


def test_riesgo_abierto_con_fecha_ayer_esta_vencido() -> None:
    assert esta_vencido(
        {"estado": "en_remediacion", "fecha_objetivo": "2026-11-28"}, date(2026, 11, 29)
    )


def test_fecha_de_hoy_no_esta_vencida_y_cerrado_nunca_vence() -> None:
    hoy = date(2026, 11, 29)
    assert not esta_vencido({"estado": "abierta", "fecha_objetivo": hoy.isoformat()}, hoy)
    assert not esta_vencido({"estado": "cerrada", "fecha_objetivo": "2026-11-01"}, hoy)


def test_aceptacion_vigente_exige_tipo_y_fecha_futura_o_hoy() -> None:
    hoy = date(2026, 11, 29)
    assert aceptacion_vigente(
        {"estado": "aceptada", "decision": "excepcion", "decision_fecha": "2026-11-29"}, hoy
    )
    assert not aceptacion_vigente(
        {"estado": "aceptada", "decision": None, "decision_fecha": "2026-12-01"}, hoy
    )
    assert not aceptacion_vigente(
        {"estado": "aceptada", "decision": "aceptacion", "decision_fecha": "2026-11-28"}, hoy
    )


def test_seguimiento_de_mes_actual_cubre_mes_y_otro_tipo_no() -> None:
    hoy = date(2026, 11, 29)
    historial = [
        {"tipo": "seguimiento", "creado_en": "2026-11-03T10:00:00Z"},
        {"tipo": "estado", "creado_en": "2026-11-28T10:00:00Z"},
    ]
    assert tiene_seguimiento_este_mes(historial, hoy)
    assert not tiene_seguimiento_este_mes(
        [{"tipo": "seguimiento", "creado_en": "2026-10-31T23:59:00Z"}], hoy
    )


def test_necesita_seguimiento_omite_cerrados_y_aceptaciones_vigentes() -> None:
    hoy = date(2026, 11, 29)
    assert not necesita_seguimiento({"estado": "cerrada"}, [], hoy)
    assert not necesita_seguimiento(
        {"estado": "aceptada", "decision": "aceptacion", "decision_fecha": "2026-12-01"},
        [],
        hoy,
    )
    assert not necesita_seguimiento(
        {"estado": "abierta"}, [{"tipo": "seguimiento", "creado_en": "2026-11-01T00:00:00Z"}], hoy
    )
    assert necesita_seguimiento({"estado": "abierta"}, [], hoy)


def test_gestion_rechaza_cierre_sin_nota_y_aceptacion_sin_fecha() -> None:
    import pytest

    from app.domain.errors import OperacionInvalidaError

    with pytest.raises(OperacionInvalidaError, match="closure validation"):
        validar_gestion(estado="cerrada", decision=None, decision_fecha=None, nota_cierre=" ")
    with pytest.raises(OperacionInvalidaError, match="expiry date"):
        validar_gestion(
            estado="aceptada", decision="aceptacion", decision_fecha=None, nota_cierre=None
        )
