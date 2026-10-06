"""Valores de configuración FALSOS para tests. Ningún secreto real."""

from typing import Any

from pydantic import SecretStr

from moveeasy.infrastructure.config import Settings

FAKE_DATABASE_URL = (
    "postgresql://moveeasy:fake-db-password-123@db.example.invalid:5432/moveeasy?sslmode=require"
)
FAKE_GEMINI_KEY = "AIza-fake-gemini-key-for-tests"
FAKE_ORIGIN = "https://app.example.com"
FAKE_JWT_SECRET = "fake-jwt-secret-for-tests-0123456789abcdef"  # noqa: S105 - falso, 43 bytes


def pro_kwargs(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "app_env": "pro",
        "database_url": SecretStr(FAKE_DATABASE_URL),
        "gemini_api_key": SecretStr(FAKE_GEMINI_KEY),
        "allowed_origins": [FAKE_ORIGIN],
        "jwt_secret": SecretStr(FAKE_JWT_SECRET),
        "analysis_daily_quota_per_user": 3,
        "analysis_global_daily_cap": 100,
        "assistant_global_daily_cap": 200,
    }
    base.update(overrides)
    return base


def pro_settings(**overrides: Any) -> Settings:
    return Settings(**pro_kwargs(**overrides))
