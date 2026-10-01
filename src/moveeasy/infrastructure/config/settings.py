from functools import lru_cache
from typing import Annotated, Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    app_env: Literal["local", "test", "production"] = "local"
    log_level: Literal["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"] = "INFO"
    # Lista separada por comas en la variable de entorno (p. ej. "https://a.com,https://b.com").
    allowed_origins: Annotated[list[str], NoDecode] = []
    app_version: str = "0.1.0"
    gemini_api_key: SecretStr | None = None
    gemini_vision_model: str = "gemini-2.5-flash"

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [o.strip() for o in value.split(",") if o.strip()]
        return value

    @model_validator(mode="after")
    def _no_wildcard_origin_in_production(self) -> "Settings":
        if self.app_env == "production" and "*" in self.allowed_origins:
            raise ValueError("ALLOWED_ORIGINS no puede contener '*' con APP_ENV=production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
