"""Configuracion de la aplicacion.

Las variables de entorno son el unico contrato entre la maquina y el proyecto.
El arranque **falla** si falta una obligatoria: una configuracion incompleta que
arranca es peor que una que se niega a arrancar, porque el fallo aparece en
produccion y no en el desarrollo.

Ver seccion 8 de docs/ARQUITECTURA.md.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    """Variables de entorno del backend.

    Ningun valor por defecto es utilizable: lo que se puede adivinar, se adivina
    mal. Las unicas excepciones son las que no son secretas y no importan para la
    seguridad.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        # `list[str` no tiene representacion JSON: sin esto, pydantic-settings
        # rechaza el valor del entorno antes de que llegue al validador.
        enable_decoding=False,
    )

    # --- Supabase -------------------------------------------------------

    supabase_url: str = Field(
        description="URL del proyecto de Supabase. Define tambien el emisor del JWT.",
    )
    supabase_anon_key: str = Field(
        description="Llave publica. La usa el frontend; nunca la llave de servicio.",
    )
    supabase_s3_endpoint: str | None = Field(
        default=None,
        description="Endpoint opcional para activar el adaptador S3 alternativo futuro.",
    )
    supabase_s3_region: str | None = Field(
        default=None,
        description="Region opcional para activar el adaptador S3 alternativo futuro.",
    )
    supabase_s3_access_key_id: str | None = Field(
        default=None,
        description="Identificador opcional para el adaptador S3 alternativo futuro.",
    )
    supabase_service_role_key: str = Field(
        description="Llave de servicio. Solo backend. Confinada al adaptador de administracion.",
    )
    supabase_jwt_secret: str | None = Field(
        default=None,
        description="Solo para proyectos con claves simetricas (HS256). Los nuevos usan JWKS.",
    )
    supabase_jwks_url: str | None = Field(
        default=None,
        description="Claves publicas para validar tokens asimetricos (RS256/ES256).",
    )
    supabase_jwt_issuer: str | None = Field(
        default=None,
        description=(
            "Emisor que se espera en el token. Si no se define, se deriva de "
            "`SUPABASE_URL`. Solo hace falta separarlo cuando la URL de conexion "
            "y la URL publica del proyecto son distintas: es lo que pasa en local "
            "con el backend en Docker, donde se conecta por `host.docker.internal` "
            "pero el navegador emite los tokens con `127.0.0.1`."
        ),
    )

    supabase_url_public: str | None = Field(
        default=None,
        description=(
            "URL **publica** del proyecto de Supabase: la que usa el "
            "navegador. Hace falta separarla de `SUPABASE_URL` cuando el "
            "backend corre en un contenedor: dentro se conecta por "
            "`host.docker.internal`, pero las URL que se le devuelven al "
            "navegador tienen que ser las publicas."
        ),
    )

    # --- Otros ----------------------------------------------------------

    database_url: str | None = Field(
        default=None,
        description="Solo para el script de validacion de migraciones en desarrollo.",
    )
    max_upload_mb: int = Field(default=50, ge=1, le=200)
    cors_origins: list[str] = Field(
        default_factory=list,
        description="Origenes permitidos. Se leen separados por comas.",
    )
    log_level: str = Field(default="INFO")

    # --- Correo ---------------------------------------------------------
    #
    # El proveedor de correo se elige por entorno (HU-03, seccion 4). En local
    # el servidor es Mailpit, que `supabase start` levanta en `localhost:1025`
    # y sin autenticacion; en produccion es un SMTP con usuario y contrasena.

    email_from: str = Field(
        default="risk-app@localhost",
        description="Remitente del correo de credenciales.",
    )
    email_smtp_host: str = Field(default="localhost", description="Servidor SMTP.")
    email_smtp_port: int = Field(default=1025, ge=1, le=65535)
    email_smtp_usuario: str | None = Field(
        default=None,
        description="Usuario del SMTP. Vacio = sin autenticacion (Mailpit en local).",
    )
    email_smtp_contrasena: str | None = Field(
        default=None,
        description="Contrasena del SMTP. Nunca tiene un valor por defecto.",
    )
    email_smtp_tls: bool = Field(
        default=False,
        description="Negociar TLS con el servidor SMTP antes de enviar.",
    )

    # --- Motor IA -------------------------------------------------------

    maximo_temperatura: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Tope del parametro de temperatura del motor (HU-04, seccion 4).",
    )
    modelos_disponibles: list[str] = Field(
        default_factory=list,
        description=(
            "Recorte del catalogo de modelos del navegador. Vacio significa "
            "todos los del catalogo (HU-04, seccion 4)."
        ),
    )
    deepseek_api_key: str | None = Field(
        default=None,
        description="API key for the temporary local-only DeepSeek analysis adapter.",
    )

    @field_validator("modelos_disponibles", mode="before")
    @classmethod
    def _separar_modelos(cls, valor: object) -> object:
        """Acepta la lista separada por comas que llega del `.env`.

        Sin este validador, pydantic-settings intenta parsear el texto como
        JSON y falla antes de que el validador vea el valor.
        """
        if isinstance(valor, str):
            return [modelo.strip() for modelo in valor.split(",") if modelo.strip()]
        return valor

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _partir_origenes(cls, valor: object) -> object:
        """Acepta la lista separada por comas que llega del `.env`.

        Sin este validador, pydantic-settings intenta parsear el texto como JSON
        y falla antes de que el validador vea el valor.
        """
        if isinstance(valor, str):
            return [origen.strip() for origen in valor.split(",") if origen.strip()]
        return valor

    @field_validator("cors_origins")
    @classmethod
    def _sin_comodines(cls, valor: list[str]) -> list[str]:
        """`*` con credenciales es una combinacion que el navegador rechaza.

        Y aunque la aceptara, abriria la API a cualquier pagina. Se falla al arrancar
        en lugar de aceptarlo en silencio.
        """
        if "*" in valor:
            raise ValueError(
                "CORS_ORIGINS no puede contener '*' con credenciales: lista los origenes.",
            )
        return valor

    @property
    def jwt_issuer(self) -> str:
        """Emisor del JWT.

        Supabase emite los tokens en `{URL_PUBLICA}/auth/v1`. La URL **publica**
        del proyecto no siempre es la misma que la de **conexion**: dentro de un
        contenedor, el backend se conecta por `host.docker.internal`, pero el
        token lo emite el navegador contra la URL publica. Por eso el emisor se
        puede fijar aparte, y si no se fija se deriva de `SUPABASE_URL`, que es
        lo correcto cuando ambas coinciden (la nube).
        """
        if self.supabase_jwt_issuer:
            return self.supabase_jwt_issuer.rstrip("/")
        return f"{self.supabase_url.rstrip('/')}/auth/v1"

    @property
    def url_public(self) -> str:
        """URL **publica** del proyecto de Supabase.

        Es la que el navegador puede pedir. Dentro de un contenedor, el
        backend se conecta por `host.docker.internal`, pero cualquier URL que
        se le devuelva al navegador tiene que ser la publica: `host.docker`
        no resuelve fuera de Docker y la peticion falla con "Failed to
        fetch". Si no se fija, se usa la de conexion, que es lo correcto
        cuando ambas coinciden (la nube).
        """
        if self.supabase_url_public:
            return self.supabase_url_public.rstrip("/")
        return self.supabase_url.rstrip("/")

    @property
    def jwks_url(self) -> str:
        """URL del conjunto de claves publicas del proyecto."""
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        return f"{self.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"


@lru_cache(maxsize=1)
def obtener_config() -> Config:
    """Configuracion del proceso. Se cachea: leer el entorno cuesta y no cambia.

    El cache hace que un fallo de arranque se reporte una vez, no en cada peticion.
    """
    return Config()  # type: ignore[call-arg]
