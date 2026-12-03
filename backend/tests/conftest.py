"""Isolate unit tests from the developer's environment.

Unit tests exercise **logic**, not the developer's machine. If they read the local
`.env` file or shell environment variables, results depend on the machine: tests
may pass on one computer and fail on another even though the code has not changed.

This has happened before. With a `.env` file present, `Config(**data)` did not fail
when a required variable was missing: pydantic-settings reads the file with priority
over arguments, and the environment supplied the value. The test "there is no usable
default" stopped checking what it was supposed to check.

This file keeps the environment clean for the entire test session.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from app.config import Config

# Variables read by the application from the environment. Clear them before each test
# so no local value leaks into the result.
ENVIRONMENT_VARIABLES = (
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "SUPABASE_JWT_SECRET",
    "SUPABASE_JWKS_URL",
    "DATABASE_URL",
    "MAX_UPLOAD_MB",
    "CORS_ORIGINS",
    "LOG_LEVEL",
    "EMAIL_FROM",
    "EMAIL_SMTP_HOST",
    "EMAIL_SMTP_PORT",
    "EMAIL_SMTP_USERNAME",
    "EMAIL_SMTP_PASSWORD",
    "EMAIL_SMTP_TLS",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Remove environment variables before each test.

    Autouse applies to every test in the suite without requiring each test to
    request the fixture. A `.env` file in the working directory is also neutralized
    because `Config` reads it when instantiated.
    """
    for variable in ENVIRONMENT_VARIABLES:
        monkeypatch.delenv(variable, raising=False)

    # `Config` looks for `.env` in the working directory. Tell it not to read it:
    # during a test, the developer's `.env` is not the source of configuration.
    monkeypatch.setattr(
        Config,
        "model_config",
        {**Config.model_config, "env_file": None},
    )

    yield
