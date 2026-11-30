"""Pruebas del estado publicado del catalogo de motores."""

from __future__ import annotations

from dataclasses import replace

from app.domain.entities import modelo_motor


def test_modelos_inactivos_no_se_publican_ni_se_guardan(monkeypatch) -> None:
    """Un modelo marcado inactivo sale del catalogo validable y seleccionable."""
    motor = modelo_motor.buscar_modelo("deepseek-chat")
    assert motor is not None
    monkeypatch.setattr(
        modelo_motor,
        "CATALOGO_MODELOS",
        tuple(
            replace(item, estado="inactivo") if item.clave == "deepseek-chat" else item
            for item in modelo_motor.CATALOGO_MODELOS
        ),
    )

    claves = {item.clave for item in modelo_motor.modelos_del_catalogo()}
    assert "deepseek-chat" not in claves
    assert all(item.estado == "activo" for item in modelo_motor.modelos_del_catalogo())
