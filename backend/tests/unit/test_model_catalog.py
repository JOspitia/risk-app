"""Tests for the published state of the model catalog."""

from __future__ import annotations

from dataclasses import replace

from app.domain.entities import model_engine


def test_inactive_models_are_not_published_or_saved(monkeypatch) -> None:
    """A model marked inactive is excluded from validation and selection."""
    motor = model_engine.find_model("deepseek-chat")
    assert motor is not None
    monkeypatch.setattr(
        model_engine,
        "CATALOGO_MODELOS",
        tuple(
            replace(item, status="inactivo") if item.clave == "deepseek-chat" else item
            for item in model_engine.CATALOGO_MODELOS
        ),
    )

    claves = {item.clave for item in model_engine.modelos_del_catalogo()}
    assert "deepseek-chat" not in claves
    assert all(item.status == "activo" for item in model_engine.modelos_del_catalogo())
