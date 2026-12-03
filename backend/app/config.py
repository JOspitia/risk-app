"""Application configuration.

Environment variables are the only contract between the machine and the project.
Startup **fails** if a required value is missing: incomplete configuration that
starts is worse than configuration that refuses to start, because the failure
would appear in production instead of development.

See section 8 of docs/ARCHITECTURE.md.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    """Backend environment variables.

    No default value is usable: anything guessed is likely to be guessed wrong.
    The only exceptions are values that are not secret and do not affect security.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        # `list[str]` has no JSON representation: without this, pydantic-settings
        # rejects the environment value before it reaches the validator.
        enable_decoding=False,
    )

    # --- Supabase -------------------------------------------------------

    supabase_url: str = Field(
        description="Supabase project URL. It also defines the JWT issuer.",
    )
    supabase_anon_key: str = Field(
        description="Public key. Used by the frontend; never use the service key.",
    )
    supabase_s3_endpoint: str | None = Field(
        default=None,
        description="Optional endpoint for enabling the future alternative S3 adapter.",
    )
    supabase_s3_region: str | None = Field(
        default=None,
        description="Optional region for enabling the future alternative S3 adapter.",
    )
    supabase_s3_access_key_id: str | None = Field(
        default=None,
        description="Optional identifier for the future alternative S3 adapter.",
    )
    supabase_service_role_key: str = Field(
        description="Service key. Backend only. Restricted to the administration adapter.",
    )
    supabase_jwt_secret: str | None = Field(
        default=None,
        description="Only for projects with symmetric keys (HS256). New projects use JWKS.",
    )
    supabase_jwks_url: str | None = Field(
        default=None,
        description="Public keys for validating asymmetric tokens (RS256/ES256).",
    )
    supabase_jwt_issuer: str | None = Field(
        default=None,
        description=(
            "Expected token issuer. If unset, it is derived from "
            "`SUPABASE_URL`. Set it separately only when the connection URL and "
            "public project URL differ, as they do locally with the backend in "
            "Docker: it connects through `host.docker.internal`, while the browser "
            "issues tokens through `127.0.0.1`."
        ),
    )

    supabase_url_public: str | None = Field(
        default=None,
        description=(
            "The **public** Supabase project URL used by the browser. Set it "
            "separately from `SUPABASE_URL` when the backend runs in a container: "
            "it connects through `host.docker.internal`, but URLs returned to the "
            "browser must be public."
        ),
    )

    # --- Other ----------------------------------------------------------

    database_url: str | None = Field(
        default=None,
        description="Only for the development migration validation script.",
    )
    max_upload_mb: int = Field(default=50, ge=1, le=200)
    cors_origins: list[str] = Field(
        default_factory=list,
        description="Allowed origins, separated by commas.",
    )
    log_level: str = Field(default="INFO")

    # --- Email ----------------------------------------------------------
    #
    # The email provider is selected per environment (HU-03, section 4). Locally,
    # Mailpit runs at `localhost:1025` when started by `supabase start`, without
    # authentication; production uses an SMTP server with a username and password.

    email_from: str = Field(
        default="risk-app@localhost",
        description="Sender address for credential emails.",
    )
    email_smtp_host: str = Field(default="localhost", description="SMTP server.")
    email_smtp_port: int = Field(default=1025, ge=1, le=65535)
    email_smtp_username: str | None = Field(
        default=None,
        description="SMTP username. Empty means no authentication (local Mailpit).",
    )
    email_smtp_password: str | None = Field(
        default=None,
        description="SMTP password. It never has a default value.",
    )
    email_smtp_tls: bool = Field(
        default=False,
        description="Negotiate TLS with the SMTP server before sending.",
    )

    # --- AI engine ------------------------------------------------------

    maximo_temperatura: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Maximum engine temperature parameter (HU-04, section 4).",
    )
    modelos_disponibles: list[str] = Field(
        default_factory=list,
        description=(
            "Subset of the browser model catalog. Empty means all catalog models "
            "(HU-04, section 4)."
        ),
    )
    deepseek_api_key: str | None = Field(
        default=None,
        description="API key for the temporary local-only DeepSeek analysis adapter.",
    )

    @field_validator("modelos_disponibles", mode="before")
    @classmethod
    def _split_models(cls, value: object) -> object:
        """Accept the comma-separated list provided by `.env`.

        Without this validator, pydantic-settings tries to parse the text as JSON
        and fails before the validator can see the value.
        """
        if isinstance(value, str):
            return [model_name.strip() for model_name in value.split(",") if model_name.strip()]
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Accept the comma-separated list provided by `.env`.

        Without this validator, pydantic-settings tries to parse the text as JSON
        and fails before the validator can see the value.
        """
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def _reject_wildcards(cls, value: list[str]) -> list[str]:
        """Browsers reject `*` when credentials are enabled.

        Even if accepted, it would expose the API to every website. Fail at startup
        rather than accepting it silently.
        """
        if "*" in value:
            raise ValueError(
                "CORS_ORIGINS cannot contain '*' with credentials; list the allowed origins.",
            )
        return value

    @property
    def jwt_issuer(self) -> str:
        """JWT issuer.

        Supabase issues tokens at `{PUBLIC_URL}/auth/v1`. The project's **public**
        URL is not always the same as its **connection** URL: inside a container,
        the backend connects through `host.docker.internal`, while the browser
        obtains tokens from the public URL. The issuer can therefore be set
        separately; if unset, it is derived from `SUPABASE_URL`, which is correct
        when both URLs match (the cloud deployment).
        """
        if self.supabase_jwt_issuer:
            return self.supabase_jwt_issuer.rstrip("/")
        return f"{self.supabase_url.rstrip('/')}/auth/v1"

    @property
    def url_public(self) -> str:
        """The **public** URL of the Supabase project.

        This is the URL the browser can request. Inside a container, the backend
        connects through `host.docker.internal`, but any URL returned to the
        browser must be public: `host.docker` does not resolve outside Docker and
        the request fails with "Failed to fetch". If unset, the connection URL is
        used, which is correct when both URLs match (the cloud deployment).
        """
        if self.supabase_url_public:
            return self.supabase_url_public.rstrip("/")
        return self.supabase_url.rstrip("/")

    @property
    def jwks_url(self) -> str:
        """URL of the project's public key set."""
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        return f"{self.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"


@lru_cache(maxsize=1)
def get_config() -> Config:
    """Process configuration. It is cached because reading the environment is costly
    and its values do not change.

    Caching ensures a startup failure is reported once, not on every request.
    """
    return Config()  # type: ignore[call-arg]
