"""The SMTP adapter reports causes without logging message data."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch

import pytest

from app.adapters.email.smtp import SMTPEmailNotifier
from app.config import Config

pytestmark = pytest.mark.unit


def _notifier() -> SMTPEmailNotifier:
    """Build the SMTP adapter with a local test configuration."""
    config = cast(
        Config,
        SimpleNamespace(
            email_smtp_host="host.docker.internal",
            email_smtp_port=1025,
            email_from="risk-app@localhost",
            email_smtp_username=None,
            email_smtp_password=None,
            email_smtp_tls=False,
        ),
    )
    return SMTPEmailNotifier(config)


@pytest.mark.asyncio
async def test_connection_failure_is_logged_without_content_or_recipients(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """SMTP failure logs omit recipients and email content."""
    notifier = _notifier()
    with (
        patch.object(
            notifier,
            "_send",
            side_effect=ConnectionRefusedError("private-recipient@example.test private body"),
        ),
        caplog.at_level(logging.ERROR, logger="app.adapters.email.smtp"),
        pytest.raises(ConnectionRefusedError),
    ):
        await notifier.send_message(
            ["private-recipient@example.test"],
            "Private subject",
            "private body",
        )

    assert "SMTP follow-up connection failed" in caplog.text
    assert "host.docker.internal" in caplog.text
    assert "ConnectionRefusedError" in caplog.text
    assert "private-recipient@example.test" not in caplog.text
    assert "private body" not in caplog.text
