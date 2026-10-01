import pytest

from moveeasy.infrastructure.config import get_settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for var in (
        "APP_ENV",
        "LOG_LEVEL",
        "ALLOWED_ORIGINS",
        "APP_VERSION",
        "GEMINI_API_KEY",
        "GEMINI_VISION_MODEL",
        "RATE_LIMIT_ANALYZE",
        "MAX_BODY_BYTES",
        "TRUSTED_PROXY_HOPS",
        "RATE_LIMIT_PACKING",
        "MAX_BODY_BYTES_PACKING",
    ):
        monkeypatch.delenv(var, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
