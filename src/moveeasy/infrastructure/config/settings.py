from functools import lru_cache
from typing import Annotated, Literal

from limits import parse as parse_rate_limit
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    # Solo variables de entorno (12-factor): ningún .env* se lee desde la aplicación. Docker
    # compose las inyecta con `env_file`, y los tests no pueden heredar el fichero de nadie.
    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore")

    # Obligatoria y sin valor por defecto: olvidarla nunca deja la app en un modo por defecto.
    app_env: Literal["dev", "pro"]
    log_level: Literal["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"] = "INFO"
    # Lista separada por comas en la variable de entorno (p. ej. "https://a.com,https://b.com").
    allowed_origins: Annotated[list[str], NoDecode] = []
    app_version: str = "0.1.0"
    gemini_api_key: SecretStr | None = None
    gemini_vision_model: str = "gemini-2.5-flash"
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

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [o.strip() for o in value.split(",") if o.strip()]
        return value

    @field_validator("rate_limit_analyze", "rate_limit_packing")
    @classmethod
    def _valid_rate_limit(cls, value: str) -> str:
        parse_rate_limit(value)  # ValueError si el formato es inválido: la app no arranca
        return value

    @model_validator(mode="after")
    def _no_wildcard_origin_in_pro(self) -> "Settings":
        if self.app_env == "pro" and "*" in self.allowed_origins:
            raise ValueError("ALLOWED_ORIGINS no puede contener '*' con APP_ENV=pro")
        return self


@lru_cache
def get_settings() -> Settings:
    # Los campos obligatorios (APP_ENV) los lee BaseSettings del entorno; mypy no lo sabe.
    return Settings()  # type: ignore[call-arg]
