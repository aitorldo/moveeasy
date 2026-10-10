import os

import pytest

from moveeasy.infrastructure.config import get_settings

# Variables que leen los Settings: ninguna puede colarse desde el entorno de quien ejecuta.
_CONFIG_VARS = (
    "LOG_LEVEL",
    "ALLOWED_ORIGINS",
    "APP_VERSION",
    "GEMINI_API_KEY",
    "GEMINI_VISION_MODEL",
    "GEMINI_THINKING_LEVEL",
    "DATABASE_URL",
    "MIGRATION_DATABASE_URL",
    "JWT_SECRET",
    "JWT_ISSUER",
    "REFRESH_COOKIE_PATH",
    "RATE_LIMIT_LOGIN",
    "RATE_LIMIT_LOGIN_IP",
    "RATE_LIMIT_REGISTER",
    "RATE_LIMIT_REFRESH",
    "RATE_LIMIT_ANALYZE_USER",
    "MAX_MOVES_PER_USER",
    "MAX_ROOMS_PER_MOVE",
    "MAX_ITEMS_PER_ROOM",
    "MAX_OBJECT_VOLUME_M3",
    "MAX_PLAN_BOXES",
    "UNCATALOGED_VOLUME_MIN_M3",
    "UNCATALOGED_VOLUME_MAX_M3",
    "RATE_LIMIT_WRITE_USER",
    "RATE_LIMIT_WRITE_IP",
    "MAX_BODY_BYTES_INVENTORY",
    "MAX_BOXES_PER_PDF",
    "LABEL_RENDER_TIMEOUT_S",
    "MAX_LABEL_PDF_BYTES",
    "RATE_LIMIT_BOX_LABELS",
    "PLANNER_TIMEZONE",
    "MAX_PLANNER_CUSTOM_ITEMS",
    "MAX_PLANNER_ITEMS",
    "RATE_LIMIT_PLANNER_WRITE",
    "RATE_LIMIT_PLANNER_REGENERATE",
    "MAX_BODY_BYTES_AUTH",
    "ANALYSIS_DAILY_QUOTA_PER_USER",
    "ANALYSIS_GLOBAL_DAILY_CAP",
    "ASSISTANT_ENABLED",
    "ASSISTANT_MAX_MESSAGE_CHARS",
    "ASSISTANT_MAX_HISTORY_MESSAGES",
    "ASSISTANT_MAX_OUTPUT_TOKENS",
    "ASSISTANT_REQUEST_TIMEOUT_S",
    "ASSISTANT_RATE_LIMIT_PER_MINUTE",
    "ASSISTANT_DAILY_MESSAGE_QUOTA",
    "ASSISTANT_GLOBAL_DAILY_CAP",
    "ASSISTANT_RETRIEVAL_TOP_K",
    "ASSISTANT_MIN_SIMILARITY",
    "ASSISTANT_SEARCH_TIMEOUT_S",
    "ASSISTANT_LLM_MODEL",
    "ASSISTANT_EMBEDDING_MODEL",
    "ASSISTANT_EMBEDDING_DIM",
    "ASSISTANT_AGENT_MAX_STEPS",
    "ASSISTANT_AGENT_MAX_TOOL_CALLS",
    "ASSISTANT_TOOL_TIMEOUT_S",
    "ASSISTANT_TOOL_MAX_ITEMS",
    "ASSISTANT_TOOL_MAX_RESULT_CHARS",
    "DB_POOL_SIZE",
    "DB_MAX_OVERFLOW",
    "JWT_AUDIENCE",
    "ACCESS_TOKEN_TTL_MINUTES",
    "REFRESH_TOKEN_TTL_DAYS",
    "ARGON2_TIME_COST",
    "ARGON2_MEMORY_COST_KIB",
    "ARGON2_PARALLELISM",
    "RATE_LIMIT_ANALYZE",
    "MAX_BODY_BYTES",
    "TRUSTED_PROXY_HOPS",
    "RATE_LIMIT_PACKING",
    "BUDGET_TARIFF_PATH",
    "MUNICIPALITIES_PATH",
    "BUDGET_ALLOW_SYNTHETIC",
    "TARIFF_MAX_AGE_DAYS",
    "RATE_LIMIT_BUDGET",
    "RATE_LIMIT_MUNICIPALITIES",
    "REGISTRATION_MODE",
    "CAPTCHA_PROVIDER",
    "CAPTCHA_SITE_KEY",
    "CAPTCHA_SECRET_KEY",
    "CAPTCHA_ALLOWED_HOSTNAMES",
    "CAPTCHA_TIMEOUT_SECONDS",
    "MAX_BODY_BYTES_PACKING",
)


def pytest_configure(config: pytest.Config) -> None:
    """Fija APP_ENV=dev para toda la sesión, antes de importar `moveeasy.main`.

    `moveeasy.main` crea la app al importarse y APP_ENV es obligatoria (sin valor por defecto).
    Si quien ejecuta los tests tiene APP_ENV con otro valor (p. ej. `pro`), se aborta: una
    suite no debe arrancar nunca con la configuración de producción.
    """
    ambient = os.environ.get("APP_ENV")
    if ambient not in (None, "dev"):
        raise pytest.UsageError(
            "APP_ENV está definido con un valor distinto de 'dev'. Los tests fijan APP_ENV=dev "
            "ellos mismos y se niegan a ejecutarse con otro entorno heredado."
        )
    os.environ["APP_ENV"] = "dev"


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")  # explícito en cada test, no heredado
    for var in _CONFIG_VARS:
        monkeypatch.delenv(var, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
