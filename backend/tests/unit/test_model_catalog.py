"""Tests for the published state of the model catalog."""

from __future__ import annotations

from dataclasses import replace

from app.domain.entities import model_engine


def test_inactive_models_are_not_published_or_saved(monkeypatch) -> None:
    """A model marked inactive is excluded from validation and selection."""
    engine = model_engine.find_model("deepseek-chat")
    assert engine is not None
    monkeypatch.setattr(
        model_engine,
        "MODEL_CATALOG",
        tuple(
            replace(item, status="inactive") if item.key == "deepseek-chat" else item
            for item in model_engine.MODEL_CATALOG
        ),
    )

    keys = {item.key for item in model_engine.catalog_models()}
    assert "deepseek-chat" not in keys
    assert all(item.status == "active" for item in model_engine.catalog_models())
