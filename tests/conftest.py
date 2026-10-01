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
    ):
        monkeypatch.delenv(var, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
