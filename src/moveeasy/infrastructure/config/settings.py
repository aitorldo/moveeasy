import re
import secrets
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from limits import parse as parse_rate_limit
from pydantic import (
    Field,
    PrivateAttr,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from moveeasy.domain.registration import RegistrationMode
from moveeasy.infrastructure.config.database_url import check_database_url

LogLevel = Literal["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"]
ThinkingLevel = Literal["minimal", "low", "medium", "high"]

# http(s)://host[:puerto]: sin comodines, sin ruta, sin credenciales ni query.
_ORIGIN = re.compile(
    r"https?://(?:[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?|\[[0-9A-Fa-f:]+\])(?::\d{1,5})?"
)


_HOSTNAME = re.compile(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?")
# Único caso en que un origen http:// es válido en pro: `make pro` en local (spec 05b RN-13).
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})

MIN_JWT_SECRET_BYTES = 32
DEV_DAILY_QUOTA_PER_USER = 20
DEV_GLOBAL_DAILY_CAP = 10000
DEV_ASSISTANT_GLOBAL_DAILY_CAP = (
    200  # spec 07a RN-18; en pro es obligatoria y sin valor por defecto
)


def _check_postgres_url(value: SecretStr | None) -> SecretStr | None:
    if value is not None and not value.get_secret_value().startswith(
        ("postgresql://", "postgres://")
    ):
        raise ValueError(
            "DATABASE_URL/MIGRATION_DATABASE_URL: deben empezar por postgresql:// o postgres://"
        )
    return value


class ConfigurationError(Exception):
    """La configuración es inválida. El mensaje nombra variables, nunca sus valores."""


class Settings(BaseSettings):
    # Solo variables de entorno (12-factor): ningún .env* se lee desde la aplicación. Docker
    # compose las inyecta con `env_file`, y los tests no pueden heredar el fichero de nadie.
    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore")

    # Obligatoria y sin valor por defecto: olvidarla nunca deja la app en un modo por defecto.
    app_env: Literal["dev", "pro"]
    # Por defecto depende del entorno (ver `effective_log_level`).
    log_level: LogLevel | None = None
    # Lista separada por comas en la variable de entorno. Obligatoria en `pro`.
    allowed_origins: Annotated[list[str], NoDecode] = []
    app_version: str = "0.1.0"
    # Secretos: SecretStr para que no salgan en repr, logs ni mensajes de error.
    gemini_api_key: SecretStr | None = None  # obligatoria en `pro`
    gemini_vision_model: str = "gemini-2.5-flash"
    # Nivel de razonamiento de los modelos Gemini que lo admiten. None (por defecto) = no se envía
    # nada y el modelo usa el suyo, que es el comportamiento de la spec 01.
    gemini_thinking_level: ThinkingLevel | None = None
    database_url: SecretStr | None = None  # obligatoria en `pro`
    # Conexión DIRECTA para Alembic (nunca el pooler de transacciones de Supabase). Si falta, se
    # usa DATABASE_URL.
    migration_database_url: SecretStr | None = None
    # Límite de peticiones por IP en POST /api/v1/rooms/analyze (formato de `limits`).
    rate_limit_analyze: str = "10/minute"
    # Tope del cuerpo HTTP (~11 MB); corta antes de leer el fichero entero en memoria.
    max_body_bytes: int = Field(default=11 * 1024 * 1024, gt=0)
    # Proxies de confianza delante de la app (Cloud Run directo = 1). 0 = ignorar
    # X-Forwarded-For y usar la IP del socket: así el cliente no puede falsear su IP.
    trusted_proxy_hops: int = Field(default=0, ge=0)
    # POST /api/v1/packing/estimate (spec 02 §8): más permisivo, no consume cuota de LLM.
    rate_limit_packing: str = "30/minute"
    max_body_bytes_packing: int = Field(default=256 * 1024, gt=0)

    # --- Control de registro y captcha (spec 03c) ---
    # Ausente = `closed` (fail-closed); un valor no válido impide arrancar.
    registration_mode: RegistrationMode = RegistrationMode.CLOSED
    captcha_provider: Literal["turnstile", "disabled"] = "disabled"
    captcha_site_key: str | None = None  # pública: se sirve en /config/public
    captcha_secret_key: SecretStr | None = None  # SECRETO: nunca en logs ni respuestas
    # Vacío = sin comprobación del hostname (aviso en logs al arrancar)
    captcha_allowed_hostnames: Annotated[list[str], NoDecode] = []
    captcha_timeout_seconds: float = Field(default=3, gt=0, le=30)

    # --- Presupuesto orientativo (spec 11) ---
    # None = ruta por defecto en `data/`. Si el tarifario no existe, el presupuesto queda no
    # disponible; si existe y es inválido, la app no arranca.
    budget_tariff_path: Path | None = None
    municipalities_path: Path | None = None
    # Solo para PRUEBAS en pro: permite usar un tarifario/catálogo `synthetic` (importes ficticios).
    # La pantalla los marca como «Datos de prueba». Debe estar apagado con datos reales.
    budget_allow_synthetic: bool = False
    tariff_max_age_days: int = Field(default=180, ge=1, le=3650)
    rate_limit_budget: str = "20/minute"  # cálculo: lee el plan de cajas
    rate_limit_municipalities: str = "120/minute"  # autocompletado

    # --- Autenticación (spec 03) ---
    # Obligatoria en `pro`. En dev, si falta, se genera una efímera (válida solo para un proceso).
    jwt_secret: SecretStr | None = None
    jwt_issuer: str = "moveeasy"
    jwt_audience: str = "moveeasy-api"
    access_token_ttl_minutes: int = Field(default=15, gt=0)
    refresh_token_ttl_days: int = Field(default=7, gt=0)
    # Límites (spec 03, RN-9; formato de `limits`). Login: fallos permitidos por (email, IP) y
    # agregados por IP; el siguiente intento recibe 429 aunque la contraseña sea correcta.
    rate_limit_login: str = "5/15 minutes"
    rate_limit_login_ip: str = "30/15 minutes"
    rate_limit_register: str = "5/hour"
    rate_limit_refresh: str = "30/minute"
    rate_limit_analyze_user: str = "20/minute"
    # Controles de coste (spec 03b). Obligatorias en `pro` (olvidarlas no puede dejar el gasto sin
    # límite); en dev, si faltan, se usan valores holgados. 0 es válido (modo emergencia). El
    # caso de uso lee `daily_quota_limit` y `global_cap_limit`, que nunca devuelven None.
    # Cuota diaria de análisis por usuario sin override (día UTC, RN-17 de la spec 03)
    analysis_daily_quota_per_user: int | None = Field(default=None, ge=0)
    # Tope global diario; lo consumen solo los usuarios sin override
    analysis_global_daily_cap: int | None = Field(default=None, ge=0)
    max_body_bytes_auth: int = Field(default=16 * 1024, gt=0)
    # --- Asistente de chat (spec 07a §16). Todo configurable; valores de serie seguros. ---
    assistant_enabled: bool = True
    assistant_max_message_chars: int = Field(default=1000, ge=1, le=10_000)
    assistant_max_history_messages: int = Field(default=20, ge=1, le=100)
    assistant_max_output_tokens: int = Field(default=800, ge=16, le=8192)
    assistant_request_timeout_s: float = Field(default=30, gt=0, le=300)
    # Peticiones por minuto y usuario; al superarlo, ASSISTANT_RATE_LIMITED (distinto de la cuota)
    assistant_rate_limit_per_minute: int = Field(default=10, ge=1, le=600)
    # Cuota diaria de mensajes por usuario sin override (`users.assistant_quota_override`)
    assistant_daily_message_quota: int = Field(default=30, ge=0, le=100_000)
    # Tope global diario en MENSAJES (RN-20): obligatoria en pro; 0 = ningún mensaje sin override
    assistant_global_daily_cap: int | None = Field(default=None, ge=0)
    assistant_retrieval_top_k: int = Field(default=5, ge=1, le=20)
    assistant_min_similarity: float = Field(default=0.55, ge=0, le=1)
    assistant_search_timeout_s: float = Field(default=5, gt=0, le=60)
    assistant_llm_model: str = Field(default="gemini-3.5-flash-lite", min_length=1)
    assistant_embedding_model: str = Field(default="gemini-embedding-001", min_length=1)
    # La columna de embeddings es extensions.vector(768): otro valor se rechaza al buscar/ingerir
    assistant_embedding_dim: int = Field(default=768, ge=128, le=3072)
    # --- Herramientas de lectura del asistente (spec 07b §15). Acotan el coste por mensaje. ---
    assistant_agent_max_steps: int = Field(default=4, ge=1, le=10)
    assistant_agent_max_tool_calls: int = Field(default=6, ge=1, le=20)
    assistant_tool_timeout_s: float = Field(default=5, gt=0, le=60)
    assistant_tool_max_items: int = Field(default=50, ge=1, le=500)
    assistant_tool_max_result_chars: int = Field(default=6000, ge=500, le=50_000)
    # Pool de la BD por proceso (spec 07a §8.1): con el session pooler de Supabase cada conexión
    # del pool ocupa una del pooler (15 en el plan gratuito). Máx. por proceso = suma de ambas.
    db_pool_size: int = Field(default=3, ge=1, le=20)
    db_max_overflow: int = Field(default=2, ge=0, le=20)
    # --- Inventario (spec 06 §5, RN-12, RN-13). Valores de serie seguros; todos configurables. ---
    max_moves_per_user: int = Field(default=5, ge=1, le=100)
    max_rooms_per_move: int = Field(default=30, ge=1, le=200)
    max_items_per_room: int = Field(default=300, ge=1, le=2000)
    # Cajas máximas de un plan (acota el trabajo y la respuesta; RN-12)
    max_plan_boxes: int = Field(default=5000, ge=1, le=100_000)
    # Tope del volumen TOTAL de una línea de inventario (cantidad × volumen unitario)
    max_object_volume_m3: Decimal = Field(
        default=Decimal("25"), ge=Decimal("5"), le=Decimal("1000"), allow_inf_nan=False
    )
    # Cota del volumen de un objeto SIN catalogar calculado por dimensiones (RN-2)
    uncataloged_volume_min_m3: Decimal = Field(
        default=Decimal("0.01"), gt=Decimal("0"), allow_inf_nan=False
    )
    uncataloged_volume_max_m3: Decimal = Field(
        default=Decimal("3.00"), gt=Decimal("0"), le=Decimal("5"), allow_inf_nan=False
    )
    # Escrituras del inventario: por usuario (tras autenticar) y por IP, y tope del cuerpo
    rate_limit_write_user: str = "60/minute"
    rate_limit_write_ip: str = "120/minute"
    # Etiquetas de cajas en PDF (spec 08 §5.5): tope de etiquetas, tiempo y tamaño del PDF, y
    # límite de peticiones por usuario (tras autenticar)
    max_boxes_per_pdf: int = Field(default=200, ge=1, le=2000)
    label_render_timeout_s: float = Field(default=15.0, gt=0, le=120)
    max_label_pdf_bytes: int = Field(default=10 * 1024 * 1024, gt=0, le=64 * 1024 * 1024)
    rate_limit_box_labels: str = "10/minute"
    # Planificador de mudanza (spec 09): zona horaria de "hoy", límites por planificador y límites
    # de peticiones por usuario (PUT/regenerar leen el plan de cajas: más caros que el resto)
    planner_timezone: str = "Europe/Madrid"
    max_planner_custom_items: int = Field(default=100, ge=1, le=1000)
    max_planner_items: int = Field(default=300, ge=10, le=2000)
    rate_limit_planner_write: str = "60/minute"
    rate_limit_planner_regenerate: str = "6/minute"
    max_body_bytes_inventory: int = Field(default=256 * 1024, gt=0)
    # Path de la cookie de refresh: el que ve el navegador (si Next.js reenviara la API bajo
    # otra ruta, se ajusta aquí).
    refresh_cookie_path: str = "/api/v1/auth"
    # Argon2id: por defecto el perfil de RFC 9106 con poca memoria; reducibles en tests
    argon2_time_cost: int = Field(default=3, gt=0)
    argon2_memory_cost_kib: int = Field(default=65536, gt=0)
    argon2_parallelism: int = Field(default=4, gt=0)

    _jwt_secret_is_ephemeral: bool = PrivateAttr(default=False)

    @property
    def daily_quota_limit(self) -> int:
        """Cuota diaria por defecto, siempre entero (validado al arrancar)."""
        if self.analysis_daily_quota_per_user is None:
            raise ConfigurationError("ANALYSIS_DAILY_QUOTA_PER_USER: sin validar")
        return self.analysis_daily_quota_per_user

    @property
    def global_cap_limit(self) -> int:
        """Tope global diario, siempre entero (validado al arrancar)."""
        if self.analysis_global_daily_cap is None:
            raise ConfigurationError("ANALYSIS_GLOBAL_DAILY_CAP: sin validar")
        return self.analysis_global_daily_cap

    @property
    def assistant_global_cap(self) -> int:
        """Tope global diario de mensajes del asistente, siempre entero (validado al arrancar)."""
        if self.assistant_global_daily_cap is None:
            raise ConfigurationError("ASSISTANT_GLOBAL_DAILY_CAP: sin validar")
        return self.assistant_global_daily_cap

    @property
    def demo_seed_allowed(self) -> bool:
        """`make seed-demo` solo siembra el usuario de prueba en dev; nunca existe en pro."""
        return self.app_env == "dev"

    @property
    def secure_cookies(self) -> bool:
        """Cookie `Secure` obligatoria en pro (RN-13); en dev se sirve por http://localhost."""
        return self.app_env == "pro"

    @property
    def allow_dev_origins(self) -> bool:
        """En dev, además de ALLOWED_ORIGINS, se admite localhost en cualquier puerto."""
        return self.app_env != "pro"

    @property
    def jwt_secret_is_ephemeral(self) -> bool:
        return self._jwt_secret_is_ephemeral

    @property
    def effective_log_level(self) -> LogLevel:
        return self.log_level or ("DEBUG" if self.app_env == "dev" else "INFO")

    @field_validator("registration_mode", mode="before")
    @classmethod
    def _parse_registration_mode(cls, value: object) -> object:
        return RegistrationMode.parse(value) if value is None or isinstance(value, str) else value

    @field_validator("captcha_provider", mode="before")
    @classmethod
    def _normalize_captcha_provider(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("captcha_allowed_hostnames", mode="before")
    @classmethod
    def _split_hostnames(cls, value: object) -> object:
        if isinstance(value, str):
            return [h.strip().lower() for h in value.split(",") if h.strip()]
        return value

    @field_validator("captcha_allowed_hostnames")
    @classmethod
    def _valid_hostnames(cls, value: list[str]) -> list[str]:
        if not all(_HOSTNAME.fullmatch(h) for h in value):
            raise ValueError(
                "CAPTCHA_ALLOWED_HOSTNAMES: cada entrada debe ser un nombre de host "
                "(sin esquema, puerto, ruta ni '*')"
            )
        return value

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [o.strip() for o in value.split(",") if o.strip()]
        return value

    @field_validator("allowed_origins")
    @classmethod
    def _valid_origins(cls, value: list[str]) -> list[str]:
        if not all(_ORIGIN.fullmatch(origin) for origin in value):
            raise ValueError(
                "ALLOWED_ORIGINS: cada origen debe ser http(s)://host[:puerto], "
                "sin '*', ruta, credenciales ni query"
            )
        return value

    @field_validator("database_url", "migration_database_url")
    @classmethod
    def _postgres_url(cls, value: SecretStr | None) -> SecretStr | None:
        return _check_postgres_url(value)

    @field_validator("refresh_cookie_path")
    @classmethod
    def _cookie_path(cls, value: str) -> str:
        if not re.fullmatch(r"/[A-Za-z0-9/_.-]*", value):
            raise ValueError("REFRESH_COOKIE_PATH: debe ser una ruta absoluta, p. ej. /api/v1/auth")
        return value

    @field_validator("gemini_thinking_level", mode="before")
    @classmethod
    def _normalize_thinking_level(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("jwt_secret")
    @classmethod
    def _strong_jwt_secret(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and len(value.get_secret_value().encode()) < MIN_JWT_SECRET_BYTES:
            raise ValueError(f"JWT_SECRET: debe tener al menos {MIN_JWT_SECRET_BYTES} bytes")
        return value

    @field_validator(
        "rate_limit_analyze",
        "rate_limit_packing",
        "rate_limit_login",
        "rate_limit_login_ip",
        "rate_limit_register",
        "rate_limit_refresh",
        "rate_limit_analyze_user",
        "rate_limit_write_user",
        "rate_limit_write_ip",
        "rate_limit_box_labels",
        "rate_limit_planner_write",
        "rate_limit_planner_regenerate",
        "rate_limit_budget",
        "rate_limit_municipalities",
    )
    @classmethod
    def _valid_rate_limit(cls, value: str) -> str:
        parse_rate_limit(value)  # ValueError si el formato es inválido: la app no arranca
        return value

    @field_validator("planner_timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            raise ValueError(f"PLANNER_TIMEZONE: zona horaria desconocida ({value!r})") from None
        return value

    @model_validator(mode="after")
    def _uncataloged_range_is_ordered(self) -> "Settings":
        if self.uncataloged_volume_min_m3 > self.uncataloged_volume_max_m3:
            raise ValueError(
                "UNCATALOGED_VOLUME_MIN_M3 no puede ser mayor que UNCATALOGED_VOLUME_MAX_M3"
            )
        return self

    @model_validator(mode="after")
    def _pro_requires_its_variables(self) -> "Settings":
        if self.app_env != "pro":
            if self.jwt_secret is None:  # dev: efímera; con varios procesos los tokens no valdrían
                self.jwt_secret = SecretStr(secrets.token_urlsafe(48))
                self._jwt_secret_is_ephemeral = True
            if self.analysis_daily_quota_per_user is None:
                self.analysis_daily_quota_per_user = DEV_DAILY_QUOTA_PER_USER
            if self.analysis_global_daily_cap is None:
                self.analysis_global_daily_cap = DEV_GLOBAL_DAILY_CAP
            if self.assistant_global_daily_cap is None:
                self.assistant_global_daily_cap = DEV_ASSISTANT_GLOBAL_DAILY_CAP
            return self
        present = {
            "DATABASE_URL": self.database_url is not None,
            "GEMINI_API_KEY": self.gemini_api_key is not None,
            "ALLOWED_ORIGINS": bool(self.allowed_origins),
            "JWT_SECRET": self.jwt_secret is not None,
            "ANALYSIS_DAILY_QUOTA_PER_USER": self.analysis_daily_quota_per_user is not None,
            "ANALYSIS_GLOBAL_DAILY_CAP": self.analysis_global_daily_cap is not None,
            "ASSISTANT_GLOBAL_DAILY_CAP": self.assistant_global_daily_cap is not None,
        }
        missing = [name for name, ok in present.items() if not ok]
        if missing:
            raise ValueError("con APP_ENV=pro son obligatorias: " + ", ".join(missing))
        return self

    @model_validator(mode="after")
    def _pro_origins_are_https(self) -> "Settings":
        """Spec 05b RN-13: en pro, los orígenes son https:// (salvo loopback para `make pro`).

        El mensaje nombra la variable y la regla, nunca el valor.
        """
        if self.app_env == "pro":
            for origin in self.allowed_origins:
                parts = urlsplit(origin)
                if parts.scheme != "https" and (parts.hostname or "") not in _LOOPBACK_HOSTS:
                    raise ValueError(
                        "con APP_ENV=pro, ALLOWED_ORIGINS solo admite orígenes https:// "
                        "(http:// solo para localhost, 127.0.0.1 o [::1])"
                    )
        return self

    @model_validator(mode="after")
    def _captcha_configuration(self) -> "Settings":
        """Spec 03c §4.2: Turnstile exige ambas claves; `open` en pro exige Turnstile."""
        if self.registration_mode is RegistrationMode.OPEN and self.app_env == "pro":
            if self.captcha_provider != "turnstile":
                raise ValueError(
                    "con REGISTRATION_MODE=open y APP_ENV=pro, CAPTCHA_PROVIDER debe ser turnstile"
                )
        if self.captcha_provider == "turnstile":
            missing = [
                name
                for name, value in (
                    ("CAPTCHA_SITE_KEY", self.captcha_site_key),
                    ("CAPTCHA_SECRET_KEY", self.captcha_secret_key),
                )
                if value is None
                or not (value.get_secret_value() if isinstance(value, SecretStr) else value).strip()
            ]
            if missing:
                raise ValueError(
                    "con CAPTCHA_PROVIDER=turnstile son obligatorias: " + ", ".join(missing)
                )
        return self

    @property
    def registration_without_captcha(self) -> bool:
        """`open` sin captcha (solo posible en dev): el arranque lo avisa en los logs."""
        return (
            self.registration_mode is RegistrationMode.OPEN and self.captcha_provider != "turnstile"
        )

    @model_validator(mode="after")
    def _pro_database_urls(self) -> "Settings":
        """Spec 05a RN-1 a RN-3: en pro, TLS fuera del Postgres local y URL bien codificada."""
        if self.app_env == "pro":
            for var, secret in (
                ("DATABASE_URL", self.database_url),
                ("MIGRATION_DATABASE_URL", self.migration_database_url),
            ):
                if secret is not None:
                    check_database_url(
                        var,
                        secret.get_secret_value(),
                        require_tls=True,
                        forbid_transaction_port=var == "MIGRATION_DATABASE_URL",
                    )
        return self


class MigrationSettings(BaseSettings):
    """Lo único que necesita el contenedor de migraciones (mínimo privilegio): las URLs de BD.
    No exige las demás variables de `pro` (clave de Gemini, JWT...): ese contenedor no las ve."""

    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore")

    database_url: SecretStr | None = None
    # Conexión DIRECTA (nunca el pooler de transacciones de Supabase); si falta, DATABASE_URL
    migration_database_url: SecretStr | None = None

    @field_validator("database_url", "migration_database_url")
    @classmethod
    def _postgres_url(cls, value: SecretStr | None) -> SecretStr | None:
        return _check_postgres_url(value)

    @property
    def url(self) -> SecretStr:
        chosen = self.migration_database_url or self.database_url
        if chosen is None:
            raise ConfigurationError(
                "Configuración inválida: MIGRATION_DATABASE_URL o DATABASE_URL: falta (obligatoria)"
            )
        var = "MIGRATION_DATABASE_URL" if self.migration_database_url else "DATABASE_URL"
        try:  # spec 05a: las migraciones siempre exigen TLS fuera del Postgres local
            check_database_url(
                var, chosen.get_secret_value(), require_tls=True, forbid_transaction_port=True
            )
        except ValueError as exc:
            raise ConfigurationError(f"Configuración inválida: {exc}") from None
        return chosen


class AdminSettings(BaseSettings):
    """Lo único que necesita el comando de administración (mínimo privilegio): la URL de la BD.
    No exige JWT_SECRET, la clave de Gemini ni APP_ENV: el Job de administración no los recibe."""

    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore")

    database_url: SecretStr | None = None

    @field_validator("database_url")
    @classmethod
    def _postgres_url(cls, value: SecretStr | None) -> SecretStr | None:
        return _check_postgres_url(value)

    @property
    def url(self) -> SecretStr:
        if self.database_url is None:
            raise ConfigurationError("Configuración inválida: DATABASE_URL: falta (obligatoria)")
        return self.database_url


class CreateUserSettings(AdminSettings):
    """Lo que necesita `create_user` (spec 03c): la BD y los parámetros de Argon2, para que el hash
    sea idéntico al del registro de la API. No exige APP_ENV, JWT_SECRET ni la clave de Gemini."""

    argon2_time_cost: int = Field(default=3, gt=0)
    argon2_memory_cost_kib: int = Field(default=65536, gt=0)
    argon2_parallelism: int = Field(default=4, gt=0)


class IngestSettings(BaseSettings):
    """Lo único que necesita la ingesta de conocimiento (mínimo privilegio): la BD, el entorno, la
    clave de Gemini (solo pro) y el modelo de embeddings. No exige JWT_SECRET ni las cuotas."""

    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore")

    app_env: Literal["dev", "pro"] = "dev"
    database_url: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    assistant_embedding_model: str = Field(default="gemini-embedding-001", min_length=1)
    assistant_embedding_dim: int = Field(default=768, ge=128, le=3072)

    @field_validator("database_url")
    @classmethod
    def _postgres_url(cls, value: SecretStr | None) -> SecretStr | None:
        return _check_postgres_url(value)

    @model_validator(mode="after")
    def _checks(self) -> "IngestSettings":
        if self.database_url is not None:  # TLS fuera del Postgres local (spec 05a)
            check_database_url(
                "DATABASE_URL", self.database_url.get_secret_value(), require_tls=True
            )
        if self.app_env == "pro" and self.gemini_api_key is None:
            raise ValueError("con APP_ENV=pro es obligatoria: GEMINI_API_KEY")
        return self

    @property
    def url(self) -> SecretStr:
        if self.database_url is None:
            raise ConfigurationError("Configuración inválida: DATABASE_URL: falta (obligatoria)")
        return self.database_url


def _describe(exc: ValidationError) -> str:
    """Qué variables fallan y por qué, sin ningún valor.

    Un ValidationError de pydantic incluye `input_value` (los valores del entorno, secretos
    incluidos), así que nunca se imprime tal cual.
    """
    problems: list[str] = []
    for error in exc.errors(include_input=False, include_url=False):
        kind = error["type"]
        name = str(error["loc"][0]).upper() if error["loc"] else None
        if kind == "missing":
            reason = "falta (obligatoria)"
        elif kind == "literal_error":
            expected = error.get("ctx", {}).get("expected", "")
            reason = f"valor no permitido (válidos: {expected})"
        elif kind == "value_error":
            reason = error["msg"].removeprefix("Value error, ")  # texto propio, sin valores
        else:
            reason = f"valor inválido ({kind})"
        problems.append(f"{name}: {reason}" if name else reason)
    return "Configuración inválida: " + "; ".join(problems)


@lru_cache
def get_settings() -> Settings:
    try:
        # Los campos obligatorios (APP_ENV) los lee BaseSettings del entorno; mypy no lo sabe.
        return Settings()  # type: ignore[call-arg]
    except ValidationError as exc:
        raise ConfigurationError(_describe(exc)) from None  # sin encadenar el original


def get_migration_settings() -> MigrationSettings:
    try:
        return MigrationSettings()
    except ValidationError as exc:
        raise ConfigurationError(_describe(exc)) from None


def get_ingest_settings() -> IngestSettings:
    try:
        return IngestSettings()
    except ValidationError as exc:
        raise ConfigurationError(_describe(exc)) from None


def get_create_user_settings() -> CreateUserSettings:
    try:
        return CreateUserSettings()
    except ValidationError as exc:
        raise ConfigurationError(_describe(exc)) from None


def get_admin_settings() -> AdminSettings:
    try:
        return AdminSettings()
    except ValidationError as exc:
        raise ConfigurationError(_describe(exc)) from None
