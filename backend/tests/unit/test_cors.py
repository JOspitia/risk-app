"""Tests for the CORS preflight in local configuration."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.main import create_app

pytestmark = pytest.mark.unit

_ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"


def _cliente(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    config = Config(_env_file=_ENV_EXAMPLE, _env_file_encoding="utf-8")
    return TestClient(create_app(config=config, cliente_http=httpx.AsyncClient()))


@pytest.mark.parametrize(
    "origen",
    ["http://localhost:5173", "http://127.0.0.1:5173"],
)
def test_preflight_allows_local_origins(
    origen: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _cliente(monkeypatch) as cliente:
        response = cliente.options(
            "/salud",
            headers={
                "Origin": origen,
                "Access-Control-Request-Method": "GET",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origen
    assert response.headers["access-control-allow-credentials"] == "true"


def test_preflight_rejects_unexpected_origin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _cliente(monkeypatch) as cliente:
        response = cliente.options(
            "/salud",
            headers={
                "Origin": "https://atacante.example",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert response.status_code == 400
    assert response.text == "Disallowed CORS origin"
    assert "access-control-allow-origin" not in response.headers
