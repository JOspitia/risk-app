"""Pruebas del preflight CORS en la configuracion local."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.main import crear_app

pytestmark = pytest.mark.unit

_ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"


def _cliente(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    config = Config(_env_file=_ENV_EXAMPLE, _env_file_encoding="utf-8")
    return TestClient(crear_app(config=config, cliente_http=httpx.AsyncClient()))


@pytest.mark.parametrize(
    "origen",
    ["http://localhost:5173", "http://127.0.0.1:5173"],
)
def test_preflight_permite_los_origenes_locales(
    origen: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _cliente(monkeypatch) as cliente:
        respuesta = cliente.options(
            "/salud",
            headers={
                "Origin": origen,
                "Access-Control-Request-Method": "GET",
            },
        )

    assert respuesta.status_code == 200
    assert respuesta.headers["access-control-allow-origin"] == origen
    assert respuesta.headers["access-control-allow-credentials"] == "true"


def test_preflight_rechaza_un_origen_arbitrario(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with _cliente(monkeypatch) as cliente:
        respuesta = cliente.options(
            "/salud",
            headers={
                "Origin": "https://atacante.example",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert respuesta.status_code == 400
    assert respuesta.text == "Disallowed CORS origin"
    assert "access-control-allow-origin" not in respuesta.headers
