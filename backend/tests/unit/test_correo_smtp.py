"""El adaptador SMTP informa causas sin registrar datos del mensaje."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch

import pytest

from app.adapters.correo.smtp import NotificadorCorreoSMTP
from app.config import Config

pytestmark = pytest.mark.unit


def _notificador() -> NotificadorCorreoSMTP:
    config = cast(
        Config,
        SimpleNamespace(
            email_smtp_host="host.docker.internal",
            email_smtp_port=1025,
            email_from="risk-app@localhost",
            email_smtp_usuario=None,
            email_smtp_contrasena=None,
            email_smtp_tls=False,
        ),
    )
    return NotificadorCorreoSMTP(config)


@pytest.mark.asyncio
async def test_fallo_de_conexion_se_registra_sin_contenido_ni_destinatarios(
    caplog: pytest.LogCaptureFixture,
) -> None:
    notificador = _notificador()
    with (
        patch.object(
            notificador,
            "_enviar",
            side_effect=ConnectionRefusedError("private-recipient@example.test private body"),
        ),
        caplog.at_level(logging.ERROR, logger="app.adapters.correo.smtp"),
        pytest.raises(ConnectionRefusedError),
    ):
        await notificador.enviar_mensaje(
            ["private-recipient@example.test"],
            "Private subject",
            "private body",
        )

    assert "SMTP follow-up connection failed" in caplog.text
    assert "host.docker.internal" in caplog.text
    assert "ConnectionRefusedError" in caplog.text
    assert "private-recipient@example.test" not in caplog.text
    assert "private body" not in caplog.text
