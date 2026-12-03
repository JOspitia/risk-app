"""Tests for configuration.

Configuration is the project's first line of code and the source of the most
silent failures: a usable default can make startup work on a developer's
machine and fail in production.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.config import Config

pytestmark = pytest.mark.unit


class TestRequiredVariables:
    """The application does not start when a required variable is missing."""

    @pytest.mark.parametrize(
        "variable",
        ["supabase_url", "supabase_anon_key", "supabase_service_role_key"],
    )
    def test_fails_when_required_variable_is_missing(self, variable: str) -> None:
        data = {
            "supabase_url": "https://example.supabase.co",
            "supabase_anon_key": "pub",
            "supabase_service_role_key": "srv",
        }
        data.pop(variable)

        with pytest.raises(ValidationError):
            Config(**data)

    def test_has_no_usable_default(self) -> None:
        """The Supabase URL cannot have a usable default; without it, there is no project."""
        with pytest.raises(ValidationError):
            Config(
                supabase_anon_key="pub",
                supabase_service_role_key="srv",
            )


class TestTokenIssuer:
    """The expected issuer is the project's **public** URL.

    It is not always the same as the connection URL: inside a container, the
    backend connects through `host.docker.internal`, but the browser obtains
    tokens from the public URL. Confusing the two would cause every valid token
    to be rejected because of its issuer.
    """

    def test_is_derived_from_url_when_not_configured(self) -> None:
        config = Config(
            supabase_url="https://example.supabase.co",
            supabase_anon_key="pub",
            supabase_service_role_key="srv",
        )
        assert config.jwt_issuer == "https://example.supabase.co/auth/v1"

    def test_can_be_configured_separately(self) -> None:
        """The local setup with the backend running in Docker."""
        config = Config(
            supabase_url="http://host.docker.internal:54321",
            supabase_anon_key="pub",
            supabase_service_role_key="srv",
            supabase_jwt_issuer="http://127.0.0.1:54321/auth/v1",
        )
        assert config.jwt_issuer == "http://127.0.0.1:54321/auth/v1"

    def test_jwks_remains_derived_from_connection_url(self) -> None:
        """Public keys are fetched from the project's connection URL, not its issuer URL."""
        config = Config(
            supabase_url="http://host.docker.internal:54321",
            supabase_anon_key="pub",
            supabase_service_role_key="srv",
            supabase_jwt_issuer="http://127.0.0.1:54321/auth/v1",
        )
        assert config.jwks_url == (
            "http://host.docker.internal:54321/auth/v1/.well-known/jwks.json"
        )


class TestCorsOrigins:
    """CORS with credentials and `*` is a disallowed combination."""

    def test_splits_comma_separated_list(self) -> None:
        config = Config(
            supabase_url="https://example.supabase.co",
            supabase_anon_key="pub",
            supabase_service_role_key="srv",
            cors_origins="http://localhost:5173, http://127.0.0.1:5173",
        )
        assert config.cors_origins == [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]

    def test_rejects_wildcard(self) -> None:
        with pytest.raises(ValidationError, match="CORS_ORIGINS"):
            Config(
                supabase_url="https://example.supabase.co",
                supabase_anon_key="pub",
                supabase_service_role_key="srv",
                cors_origins="*",
            )


class TestDerivedUrls:
    """The JWT issuer and JWKS URL are derived from the project URL."""

    def test_issuer_is_auth_v1(self) -> None:
        config = Config(
            supabase_url="https://example.supabase.co",
            supabase_anon_key="pub",
            supabase_service_role_key="srv",
        )
        assert config.jwt_issuer == "https://example.supabase.co/auth/v1"

    def test_jwks_is_derived_when_not_provided(self) -> None:
        config = Config(
            supabase_url="https://example.supabase.co",
            supabase_anon_key="pub",
            supabase_service_role_key="srv",
        )
        assert config.jwks_url == ("https://example.supabase.co/auth/v1/.well-known/jwks.json")

    def test_explicit_jwks_takes_precedence(self) -> None:
        config = Config(
            supabase_url="https://example.supabase.co",
            supabase_anon_key="pub",
            supabase_service_role_key="srv",
            supabase_jwks_url="https://other.supabase.co/jwks.json",
        )
        assert config.jwks_url == "https://other.supabase.co/jwks.json"

    def test_trailing_slash_is_not_duplicated(self) -> None:
        config = Config(
            supabase_url="https://example.supabase.co/",
            supabase_anon_key="pub",
            supabase_service_role_key="srv",
        )
        assert config.jwt_issuer == "https://example.supabase.co/auth/v1"
