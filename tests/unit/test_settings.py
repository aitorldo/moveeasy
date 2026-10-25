"""Settings por entorno (spec deployment: RN-2, RN-4, CA-4) y resto de la configuración."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from moveeasy.infrastructure.config import ConfigurationError, Settings, get_settings
from tests.settings_helpers import (
    FAKE_DATABASE_URL,
    FAKE_GEMINI_KEY,
    FAKE_JWT_SECRET,
    FAKE_ORIGIN,
)

ROOT = Path(__file__).resolve().parents[2]
PRO_VARS = {
    "APP_ENV": "pro",
    "DATABASE_URL": FAKE_DATABASE_URL,
    "GEMINI_API_KEY": FAKE_GEMINI_KEY,
    "ALLOWED_ORIGINS": FAKE_ORIGIN,
    "JWT_SECRET": FAKE_JWT_SECRET,
    "ANALYSIS_DAILY_QUOTA_PER_USER": "3",
    "ANALYSIS_GLOBAL_DAILY_CAP": "100",
    "ASSISTANT_GLOBAL_DAILY_CAP": "200",
}
REQUIRED_IN_PRO = [
    "DATABASE_URL",
    "GEMINI_API_KEY",
    "ALLOWED_ORIGINS",
    "JWT_SECRET",
    "ANALYSIS_DAILY_QUOTA_PER_USER",
    "ANALYSIS_GLOBAL_DAILY_CAP",
    "ASSISTANT_GLOBAL_DAILY_CAP",
]


def make(**kwargs) -> Settings:
    return Settings(**kwargs)


def set_pro_env(monkeypatch, **overrides):
    """Entorno `pro` completo y válido; `None` borra la variable."""
    for name, value in {**PRO_VARS, **overrides}.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)


# --- APP_ENV -----------------------------------------------------------------------------------


def test_defaults_in_dev():
    s = make()
    assert s.app_env == "dev"  # lo fija el conftest
    assert s.allowed_origins == []
    assert s.app_version == "0.1.0"
    assert s.gemini_api_key is None
    assert s.database_url is None


def test_app_env_is_required_there_is_no_default(monkeypatch):
    monkeypatch.delenv("APP_ENV")
    with pytest.raises(ValidationError, match="app_env"):
        make()


def test_empty_app_env_counts_as_missing(monkeypatch):
    monkeypatch.setenv("APP_ENV", "")
    with pytest.raises(ValidationError, match="app_env"):
        make()


@pytest.mark.parametrize("value", ["staging", "local", "production", "test", "DEV", "Pro", "prod"])
def test_invalid_app_env_fails(monkeypatch, value):
    monkeypatch.setenv("APP_ENV", value)
    with pytest.raises(ValidationError, match="app_env"):
        make()


def test_valid_dev_needs_nothing_else(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    assert make().app_env == "dev"


def test_valid_pro_with_every_required_variable(monkeypatch):
    set_pro_env(monkeypatch)
    s = make()
    assert s.app_env == "pro"
    assert s.allowed_origins == [FAKE_ORIGIN]
    assert s.gemini_api_key.get_secret_value() == FAKE_GEMINI_KEY
    assert s.database_url.get_secret_value() == FAKE_DATABASE_URL


# --- Variables obligatorias en pro (RN-4, CA-4) ------------------------------------------------


@pytest.mark.parametrize("missing", REQUIRED_IN_PRO)
def test_settings_pro_requires_each_variable(monkeypatch, missing):
    set_pro_env(monkeypatch, **{missing: None})
    with pytest.raises(ValidationError, match=missing):
        make()


@pytest.mark.parametrize("missing", REQUIRED_IN_PRO)
def test_empty_required_variable_counts_as_missing_in_pro(monkeypatch, missing):
    set_pro_env(monkeypatch, **{missing: ""})
    with pytest.raises(ValidationError, match=missing):
        make()


def test_pro_reports_every_missing_variable_at_once(monkeypatch):
    set_pro_env(
        monkeypatch,
        DATABASE_URL=None,
        GEMINI_API_KEY=None,
        ALLOWED_ORIGINS=None,
        JWT_SECRET=None,
        ANALYSIS_DAILY_QUOTA_PER_USER=None,
        ANALYSIS_GLOBAL_DAILY_CAP=None,
        ASSISTANT_GLOBAL_DAILY_CAP=None,
    )
    with pytest.raises(ValidationError) as exc_info:
        make()
    for name in REQUIRED_IN_PRO:
        assert name in str(exc_info.value)


@pytest.mark.parametrize("name", REQUIRED_IN_PRO)
def test_dev_does_not_require_those_variables(monkeypatch, name):
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.delenv(name, raising=False)
    assert make().app_env == "dev"


# --- ALLOWED_ORIGINS ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "*",
        "https://a.example,*",
        "localhost:3000",
        "app.example.com",
        "http://",
        "https://",
        "ftp://a.example",
        "javascript:alert(1)",
        "https://a.example/",
        "https://a.example/path",
        "https://*.a.example",
        "http://exa mple.com",
        "https://a.example?x=1",
        "https://user@a.example",
    ],
)
@pytest.mark.parametrize("env", ["dev", "pro"])
def test_invalid_origins_are_rejected_in_every_env(monkeypatch, env, value):
    set_pro_env(monkeypatch, APP_ENV=env, ALLOWED_ORIGINS=value)
    with pytest.raises(ValidationError, match="ALLOWED_ORIGINS"):
        make()


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("http://localhost:3000", ["http://localhost:3000"]),
        ("https://app.example.com", ["https://app.example.com"]),
        (
            " https://a.example , https://b.example:8443 ",
            ["https://a.example", "https://b.example:8443"],
        ),
        ("http://127.0.0.1:5173", ["http://127.0.0.1:5173"]),
        ("http://[::1]:3000", ["http://[::1]:3000"]),
    ],
)
def test_valid_origins_are_accepted(monkeypatch, value, expected):
    set_pro_env(monkeypatch, ALLOWED_ORIGINS=value)
    assert make().allowed_origins == expected


# --- Orígenes HTTPS en pro (spec 05b RN-13, CA-20) ----------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "http://app.example.com",
        "http://app.example.com:8080",
        "https://ok.example.com,http://bad.example.com",  # basta uno inseguro
        "http://localhost.evil.example",  # el nombre debe ser exactamente localhost
        "http://127.0.0.1.evil.example",
        "http://10.0.0.5:3000",  # IP privada: tampoco es loopback
    ],
)
def test_ca20_pro_rejects_non_https_origins_that_are_not_loopback(monkeypatch, value):
    set_pro_env(monkeypatch, ALLOWED_ORIGINS=value)
    with pytest.raises(ValidationError, match="ALLOWED_ORIGINS"):
        make()


@pytest.mark.parametrize(
    "value",
    ["http://localhost:3001", "http://127.0.0.1:3001", "http://[::1]:3001", "http://localhost"],
)
def test_ca20_pro_still_accepts_loopback_over_http_for_make_pro(monkeypatch, value):
    set_pro_env(monkeypatch, ALLOWED_ORIGINS=value)
    assert make().allowed_origins == [value]


def test_ca20_dev_keeps_accepting_http_origins(monkeypatch):
    set_pro_env(monkeypatch, APP_ENV="dev", ALLOWED_ORIGINS="http://dev.example.com")
    assert make().allowed_origins == ["http://dev.example.com"]


def test_ca20_the_https_error_names_the_variable_and_never_echoes_the_value(monkeypatch):
    set_pro_env(monkeypatch, ALLOWED_ORIGINS="http://secret-host.example.com")
    with pytest.raises(ValidationError) as excinfo:
        make()
    message = str(excinfo.value)
    assert "ALLOWED_ORIGINS" in message and "https://" in message
    assert "secret-host" not in message


def test_a2_pro_with_wildcard_origin_fails(monkeypatch):
    set_pro_env(monkeypatch, ALLOWED_ORIGINS="*")
    with pytest.raises(ValidationError, match="ALLOWED_ORIGINS"):
        make()


def test_wildcard_is_not_allowed_in_dev_either(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    with pytest.raises(ValidationError, match="ALLOWED_ORIGINS"):
        make()


def test_dev_origins_are_optional(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", "")
    assert make().allowed_origins == []


# --- DATABASE_URL ------------------------------------------------------------------------------


@pytest.mark.parametrize("value", ["mysql://u:p@h/db", "http://x", "no-es-una-url", "postgres"])
@pytest.mark.parametrize("env", ["dev", "pro"])
def test_database_url_must_be_a_postgres_url(monkeypatch, env, value):
    set_pro_env(monkeypatch, APP_ENV=env, DATABASE_URL=value)
    with pytest.raises(ValidationError, match="DATABASE_URL|database_url"):
        make()


@pytest.mark.parametrize(
    "value",
    [
        "postgresql://u:p@db-pro:5432/moveeasy",
        "postgres://u:p@db.example.com/moveeasy?sslmode=require",
    ],
)
def test_database_url_accepts_postgres_schemes(monkeypatch, value):
    set_pro_env(monkeypatch, DATABASE_URL=value)
    assert make().database_url.get_secret_value() == value


# --- Secretos: nunca salen en repr, str ni volcados --------------------------------------------


def test_secrets_are_not_exposed_anywhere(monkeypatch):
    set_pro_env(monkeypatch)
    s = make()
    shown = repr(s) + str(s) + str(s.model_dump()) + s.model_dump_json()
    for secret in (FAKE_GEMINI_KEY, FAKE_DATABASE_URL, "fake-db-password-123"):
        assert secret not in shown
    assert "**********" in shown


def test_secret_fields_are_secretstr(monkeypatch):
    from pydantic import SecretStr

    set_pro_env(monkeypatch)
    s = make()
    assert isinstance(s.gemini_api_key, SecretStr) and isinstance(s.database_url, SecretStr)


# --- ConfigurationError: nombra la variable, jamás el valor (RN-4) -----------------------------


def load_error() -> ConfigurationError:
    get_settings.cache_clear()
    with pytest.raises(ConfigurationError) as exc_info:
        get_settings()
    return exc_info.value


def test_error_names_the_missing_variable_but_not_the_values_of_the_others(monkeypatch):
    set_pro_env(monkeypatch, GEMINI_API_KEY=None)
    error = load_error()
    message = str(error)
    assert "GEMINI_API_KEY" in message
    for secret in (FAKE_DATABASE_URL, "fake-db-password-123", FAKE_ORIGIN):
        assert secret not in message


def test_error_for_an_invalid_app_env_names_it_without_printing_its_value(monkeypatch):
    monkeypatch.setenv("APP_ENV", "SUPER-SECRET-ENV-VALUE")
    error = load_error()
    assert "APP_ENV" in str(error)
    assert "SUPER-SECRET-ENV-VALUE" not in str(error) + repr(error)
    assert "dev" in str(error) and "pro" in str(error)  # orienta: valores válidos


def test_error_for_an_invalid_origin_or_url_names_the_variable_not_the_value(monkeypatch):
    set_pro_env(
        monkeypatch,
        ALLOWED_ORIGINS="javascript:alert('SECRET-ORIGIN')",
        DATABASE_URL="mysql://u:SECRET-PW@h/db",
    )
    message = str(load_error())
    assert "ALLOWED_ORIGINS" in message and "DATABASE_URL" in message
    assert "SECRET-ORIGIN" not in message and "SECRET-PW" not in message


def test_error_for_an_invalid_log_level_does_not_print_the_value(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "SECRET-LEVEL")
    message = str(load_error())
    assert "LOG_LEVEL" in message and "SECRET-LEVEL" not in message


def test_error_lists_every_problem_at_once(monkeypatch):
    set_pro_env(
        monkeypatch,
        DATABASE_URL=None,
        GEMINI_API_KEY=None,
        ALLOWED_ORIGINS=None,
        JWT_SECRET=None,
        ANALYSIS_DAILY_QUOTA_PER_USER=None,
        ANALYSIS_GLOBAL_DAILY_CAP=None,
        ASSISTANT_GLOBAL_DAILY_CAP=None,
    )
    message = str(load_error())
    assert all(name in message for name in REQUIRED_IN_PRO)


def test_error_does_not_chain_the_original_validation_error(monkeypatch):
    set_pro_env(monkeypatch, GEMINI_API_KEY=None)
    error = load_error()
    # el ValidationError original incluye `input_value` (con secretos): no debe colgar del error
    assert error.__cause__ is None
    assert error.__suppress_context__ is True


def test_error_is_not_a_validation_error_so_nothing_prints_input_values(monkeypatch):
    set_pro_env(monkeypatch, GEMINI_API_KEY=None)
    assert not isinstance(load_error(), ValidationError)


def test_a5_get_settings_is_cached():
    assert get_settings() is get_settings()


def test_get_settings_does_not_cache_failures(monkeypatch):
    monkeypatch.setenv("APP_ENV", "nope")
    load_error()
    monkeypatch.setenv("APP_ENV", "dev")
    assert get_settings().app_env == "dev"


def run_import_main(**env):
    clean = {k: v for k, v in os.environ.items() if k not in PRO_VARS}
    return subprocess.run(  # noqa: S603 - intérprete propio, argumentos fijos
        [sys.executable, "-c", "import moveeasy.main"],
        cwd=ROOT,
        env={**clean, "PYTHONPATH": str(ROOT / "src"), **env},
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_ca4_pro_with_a_missing_variable_exits_nonzero_and_names_it_without_secrets():
    result = run_import_main(
        APP_ENV="pro", DATABASE_URL=FAKE_DATABASE_URL, ALLOWED_ORIGINS=FAKE_ORIGIN
    )
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "GEMINI_API_KEY" in output
    for secret in (FAKE_DATABASE_URL, "fake-db-password-123"):
        assert secret not in output
    assert "input_value" not in output  # el traceback tampoco arrastra el ValidationError


def test_ca4_missing_app_env_exits_nonzero_and_names_it():
    result = run_import_main()
    assert result.returncode != 0
    assert "APP_ENV" in result.stdout + result.stderr


def test_ca4_a_valid_dev_environment_imports_fine():
    assert run_import_main(APP_ENV="dev").returncode == 0


# --- Nivel de log por entorno ------------------------------------------------------------------


def test_effective_log_level_defaults_per_env(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    assert make().effective_log_level == "DEBUG"
    set_pro_env(monkeypatch)
    assert make().effective_log_level == "INFO"


@pytest.mark.parametrize("env", ["dev", "pro"])
def test_log_level_override_wins_in_any_env(monkeypatch, env):
    set_pro_env(monkeypatch, APP_ENV=env, LOG_LEVEL="WARNING")
    assert make().effective_log_level == "WARNING"


def test_empty_log_level_uses_the_env_default(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "")
    assert make().effective_log_level == "DEBUG"


def test_invalid_log_level_fails(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "foo")
    with pytest.raises(ValidationError):
        make()


# --- Resto de la configuración -----------------------------------------------------------------


def test_reads_environment(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://a.example,https://b.example")
    s = make()
    assert s.effective_log_level == "INFO"
    assert s.allowed_origins == ["https://a.example", "https://b.example"]


def test_gemini_vision_model_defaults_to_flash():
    assert make().gemini_vision_model == "gemini-2.5-flash"


def test_gemini_vision_model_is_configurable_and_empty_uses_default(monkeypatch):
    monkeypatch.setenv("GEMINI_VISION_MODEL", "otro-modelo")
    assert make().gemini_vision_model == "otro-modelo"
    monkeypatch.setenv("GEMINI_VISION_MODEL", "")
    assert make().gemini_vision_model == "gemini-2.5-flash"


def test_gemini_thinking_level_is_off_by_default_and_empty_means_off(monkeypatch):
    """chore(vision): sin la variable el comportamiento es el de la spec 01 (no se envía nada)."""
    assert make().gemini_thinking_level is None
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "")
    assert make().gemini_thinking_level is None


@pytest.mark.parametrize("raw", ["minimal", "low", "medium", "high", "HIGH", " Low "])
def test_gemini_thinking_level_accepts_the_known_levels(monkeypatch, raw):
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", raw)
    assert make().gemini_thinking_level == raw.strip().lower()


def test_gemini_thinking_level_rejects_unknown_values(monkeypatch):
    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "enorme")
    with pytest.raises((ValidationError, ConfigurationError)) as err:
        make()
    assert "GEMINI_THINKING_LEVEL" in str(err.value).upper() or "gemini_thinking_level" in str(
        err.value
    )


def test_api_limits_defaults():
    s = make()
    assert s.rate_limit_analyze == "10/minute"
    assert s.max_body_bytes == 11 * 1024 * 1024
    assert s.rate_limit_packing == "30/minute"
    assert s.max_body_bytes_packing == 256 * 1024
    assert s.trusted_proxy_hops == 0


def test_api_limits_are_configurable_and_validated(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ANALYZE", "5/second")
    monkeypatch.setenv("MAX_BODY_BYTES", "2048")
    s = make()
    assert (s.rate_limit_analyze, s.max_body_bytes) == ("5/second", 2048)
    monkeypatch.setenv("RATE_LIMIT_ANALYZE", "muchas")
    with pytest.raises(ValueError):
        make()
    monkeypatch.setenv("RATE_LIMIT_ANALYZE", "10/minute")
    monkeypatch.setenv("MAX_BODY_BYTES", "0")
    with pytest.raises(ValueError):
        make()


def test_packing_limits_are_configurable_and_validated(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PACKING", "5/second")
    monkeypatch.setenv("MAX_BODY_BYTES_PACKING", "4096")
    s = make()
    assert (s.rate_limit_packing, s.max_body_bytes_packing) == ("5/second", 4096)
    monkeypatch.setenv("RATE_LIMIT_PACKING", "muchas")
    with pytest.raises(ValueError):
        make()
    monkeypatch.setenv("RATE_LIMIT_PACKING", "30/minute")
    monkeypatch.setenv("MAX_BODY_BYTES_PACKING", "0")
    with pytest.raises(ValueError):
        make()


def test_trusted_proxy_hops_validation(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    assert make().trusted_proxy_hops == 1
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "-1")
    with pytest.raises(ValueError):
        make()


# --- Spec 03: JWT_SECRET, tokens y Argon2 ------------------------------------------------------


def test_settings_pro_requires_strong_jwt_secret(monkeypatch):
    set_pro_env(monkeypatch, JWT_SECRET=None)
    with pytest.raises(ConfigurationError) as missing:
        get_settings()
    assert "JWT_SECRET" in str(missing.value)

    secret = "k" * 31  # 31 bytes: uno menos del mínimo
    set_pro_env(monkeypatch, JWT_SECRET=secret)
    get_settings.cache_clear()
    with pytest.raises(ConfigurationError) as short:
        get_settings()
    assert "JWT_SECRET" in str(short.value) and secret not in str(short.value)

    set_pro_env(monkeypatch, JWT_SECRET="k" * 32)
    get_settings.cache_clear()
    assert get_settings().jwt_secret.get_secret_value() == "k" * 32


def test_jwt_secret_minimum_counts_bytes_not_characters(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "ñ" * 16)  # 16 caracteres = 32 bytes UTF-8
    assert make().jwt_secret is not None
    monkeypatch.setenv("JWT_SECRET", "ñ" * 15)  # 30 bytes
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        make()


def test_jwt_secret_never_shows_in_repr():
    assert FAKE_JWT_SECRET not in repr(make(jwt_secret=FAKE_JWT_SECRET))


def test_dev_without_jwt_secret_gets_an_ephemeral_one():
    a, b = make(), make()
    assert a.jwt_secret is not None and len(a.jwt_secret.get_secret_value().encode()) >= 32
    assert a.jwt_secret_is_ephemeral is True
    assert a.jwt_secret.get_secret_value() != b.jwt_secret.get_secret_value()


def test_dev_with_jwt_secret_is_not_ephemeral(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", FAKE_JWT_SECRET)
    s = make()
    assert s.jwt_secret_is_ephemeral is False
    assert s.jwt_secret.get_secret_value() == FAKE_JWT_SECRET


def test_pro_secret_is_never_ephemeral(monkeypatch):
    set_pro_env(monkeypatch)
    assert make().jwt_secret_is_ephemeral is False


def test_auth_defaults():
    s = make()
    assert (s.access_token_ttl_minutes, s.refresh_token_ttl_days) == (15, 7)
    assert (s.jwt_issuer, s.jwt_audience) == ("moveeasy", "moveeasy-api")
    assert (s.argon2_time_cost, s.argon2_memory_cost_kib, s.argon2_parallelism) == (3, 65536, 4)


@pytest.mark.parametrize(
    "name",
    [
        "ACCESS_TOKEN_TTL_MINUTES",
        "REFRESH_TOKEN_TTL_DAYS",
        "ARGON2_TIME_COST",
        "ARGON2_MEMORY_COST_KIB",
        "ARGON2_PARALLELISM",
    ],
)
@pytest.mark.parametrize("value", ["0", "-1", "abc"])
def test_auth_numeric_settings_reject_invalid_values(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError, match=name.lower()):
        make()


def test_migration_database_url_validates_like_database_url(monkeypatch):
    monkeypatch.setenv("MIGRATION_DATABASE_URL", "mysql://x")
    with pytest.raises(ValidationError, match="MIGRATION_DATABASE_URL|DATABASE_URL"):
        make()


def test_refresh_cookie_path_default_and_validation(monkeypatch):
    assert make().refresh_cookie_path == "/api/v1/auth"
    monkeypatch.setenv("REFRESH_COOKIE_PATH", "/api/auth")
    assert make().refresh_cookie_path == "/api/auth"
    for bad in ("api/auth", "/a;b", "/a b", "https://x/y", "/a\r\nSet-Cookie: x=y"):
        monkeypatch.setenv("REFRESH_COOKIE_PATH", bad)
        with pytest.raises(ValidationError, match="refresh_cookie_path"):
            make()


# --- MigrationSettings (contenedor de migraciones: mínimo privilegio) ----------------------------


def test_migration_settings_prefer_the_direct_url_and_fall_back_to_database_url(monkeypatch):
    from moveeasy.infrastructure.config import get_migration_settings

    monkeypatch.setenv("DATABASE_URL", "postgresql://u:pw@pooler:5432/db?sslmode=require")
    assert "@pooler:5432/db" in get_migration_settings().url.get_secret_value()
    monkeypatch.setenv("MIGRATION_DATABASE_URL", "postgresql://u:pw@direct:5432/db?sslmode=require")
    assert "@direct:5432/db" in get_migration_settings().url.get_secret_value()


def test_migration_settings_do_not_require_the_other_pro_variables(monkeypatch):
    from moveeasy.infrastructure.config import get_migration_settings

    monkeypatch.setenv("APP_ENV", "pro")  # y sin GEMINI_API_KEY, ALLOWED_ORIGINS ni JWT_SECRET
    monkeypatch.setenv("DATABASE_URL", FAKE_DATABASE_URL)
    assert get_migration_settings().url is not None


def test_migration_settings_name_the_variable_and_never_the_value(monkeypatch):
    from moveeasy.infrastructure.config import get_migration_settings

    with pytest.raises(ConfigurationError, match="DATABASE_URL"):
        get_migration_settings().url  # noqa: B018 - sin ninguna URL
    monkeypatch.setenv("DATABASE_URL", "mysql://u:super-secret-pw@h/db")
    with pytest.raises(ConfigurationError) as info:
        get_migration_settings()
    assert "super-secret-pw" not in str(info.value)


def test_demo_seed_is_only_allowed_in_dev(monkeypatch):
    assert make().demo_seed_allowed is True
    set_pro_env(monkeypatch)
    assert make().demo_seed_allowed is False


# --- Spec 03b: cuota por defecto y tope global (RN-1, CA-6) -------------------------------------


def test_pro_settings_require_quota_and_global_cap(monkeypatch):
    """CA-6: sin alguna de las dos variables en pro, la app no arranca y el error la nombra."""
    for name in ("ANALYSIS_DAILY_QUOTA_PER_USER", "ANALYSIS_GLOBAL_DAILY_CAP"):
        set_pro_env(monkeypatch, **{name: None})
        with pytest.raises(ValidationError) as exc_info:
            make()
        assert name in str(exc_info.value)


def test_pro_accepts_an_explicit_zero_for_both_emergency_mode(monkeypatch):
    """Un 0 explícito es un valor (modo emergencia), no una variable ausente."""
    set_pro_env(monkeypatch, ANALYSIS_DAILY_QUOTA_PER_USER="0", ANALYSIS_GLOBAL_DAILY_CAP="0")
    s = make()
    assert (s.daily_quota_limit, s.global_cap_limit) == (0, 0)


def test_dev_has_roomy_defaults_and_both_are_optional(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    s = make()
    assert (s.daily_quota_limit, s.global_cap_limit) == (20, 10000)


@pytest.mark.parametrize("name", ["ANALYSIS_DAILY_QUOTA_PER_USER", "ANALYSIS_GLOBAL_DAILY_CAP"])
@pytest.mark.parametrize("value", ["-1", "abc", "1.5"])
def test_invalid_quota_values_name_the_variable_without_printing_the_value(
    monkeypatch, name, value
):
    set_pro_env(monkeypatch, **{name: value})
    with pytest.raises(ValidationError) as exc_info:
        make()
    assert name.lower() in str(exc_info.value).lower()
    with pytest.raises(ConfigurationError) as described:
        get_settings.cache_clear()
        get_settings()
    get_settings.cache_clear()
    assert name in str(described.value) and f"={value}" not in str(described.value)
    assert value not in str(described.value).replace(name, "")


def test_the_use_case_always_receives_integers_never_none(monkeypatch):
    """Los límites que llegan al caso de uso son enteros en dev y en pro; si algún día quedara un
    None (configuración sin validar), falla de forma explícita en vez de comparar con None."""
    monkeypatch.setenv("APP_ENV", "dev")
    assert isinstance(make().daily_quota_limit, int) and isinstance(make().global_cap_limit, int)
    set_pro_env(monkeypatch)
    pro = make()
    assert (pro.daily_quota_limit, pro.global_cap_limit) == (3, 100)
    unvalidated = Settings.model_construct(app_env="pro")
    with pytest.raises(ConfigurationError, match="ANALYSIS_DAILY_QUOTA_PER_USER"):
        unvalidated.daily_quota_limit  # noqa: B018
    with pytest.raises(ConfigurationError, match="ANALYSIS_GLOBAL_DAILY_CAP"):
        unvalidated.global_cap_limit  # noqa: B018


def test_ca6_pro_without_quota_variables_exits_nonzero_and_names_them():
    env = {k: v for k, v in PRO_VARS.items() if not k.startswith("ANALYSIS_")}
    result = run_import_main(**env)
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "ANALYSIS_DAILY_QUOTA_PER_USER" in output and "ANALYSIS_GLOBAL_DAILY_CAP" in output
    assert FAKE_JWT_SECRET not in output and "input_value" not in output


# --- Spec 05a: URLs de BD en pro -----------------------------------------------------------------
EXTERNAL = "postgresql://postgres.abc:pw@aws-0-eu-west-1.pooler.supabase.com:5432/postgres"


def _pro(monkeypatch, **overrides):
    for name, value in {**PRO_VARS, **overrides}.items():
        monkeypatch.setenv(name, value)


def test_pro_rejects_external_database_without_tls_naming_only_the_variable(monkeypatch):
    """CA-3: sin TLS la app no arranca; el error no lleva la URL."""
    _pro(monkeypatch, DATABASE_URL=EXTERNAL)
    get_settings.cache_clear()
    with pytest.raises(ConfigurationError) as error:
        get_settings()
    assert "DATABASE_URL: se exige TLS" in str(error.value)
    assert "pooler.supabase.com" not in str(error.value)
    get_settings.cache_clear()


def test_pro_accepts_external_database_with_tls_and_local_without(monkeypatch):
    _pro(monkeypatch, DATABASE_URL=EXTERNAL + "?sslmode=require")
    get_settings.cache_clear()
    assert get_settings().database_url is not None
    _pro(monkeypatch, DATABASE_URL="postgresql://u:p@db-pro:5432/moveeasy")
    get_settings.cache_clear()
    assert get_settings().database_url is not None
    get_settings.cache_clear()


def test_pro_rejects_transaction_pooler_for_migrations(monkeypatch):
    """RN-3."""
    transaction_pooler = EXTERNAL.replace(":5432", ":6543") + "?sslmode=require"
    _pro(monkeypatch, MIGRATION_DATABASE_URL=transaction_pooler)
    get_settings.cache_clear()
    with pytest.raises(ConfigurationError, match="MIGRATION_DATABASE_URL: el puerto 6543"):
        get_settings()
    get_settings.cache_clear()


def test_dev_does_not_require_tls(monkeypatch):
    """RN-10."""
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("DATABASE_URL", EXTERNAL)
    get_settings.cache_clear()
    assert get_settings().database_url is not None
    get_settings.cache_clear()


def test_migration_settings_require_tls_outside_the_local_database(monkeypatch):
    from moveeasy.infrastructure.config import MigrationSettings

    monkeypatch.setenv("DATABASE_URL", EXTERNAL)
    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    with pytest.raises(ConfigurationError, match="DATABASE_URL: se exige TLS"):
        _ = MigrationSettings().url
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db-dev:5432/moveeasy")
    assert MigrationSettings().url.get_secret_value().endswith("/moveeasy")


def test_migration_settings_reject_the_transaction_pooler_port_also_as_fallback(monkeypatch):
    from moveeasy.infrastructure.config import MigrationSettings

    monkeypatch.delenv("MIGRATION_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", EXTERNAL.replace(":5432", ":6543") + "?sslmode=require")
    with pytest.raises(ConfigurationError, match="DATABASE_URL: el puerto 6543"):
        _ = MigrationSettings().url


def test_pro_reports_missing_variables_before_the_database_url_checks(monkeypatch):
    """CI (docker_smoke CA-4): sin GEMINI_API_KEY el error la nombra aunque la URL no tenga TLS."""
    _pro(monkeypatch, DATABASE_URL=EXTERNAL)  # sin sslmode
    monkeypatch.delenv("GEMINI_API_KEY")
    get_settings.cache_clear()
    with pytest.raises(ConfigurationError, match="GEMINI_API_KEY"):
        get_settings()
    get_settings.cache_clear()


# --- Spec 07a: asistente y pool de BD ---------------------------------------------------------


def test_assistant_global_cap_is_required_in_pro_and_defaults_to_200_in_dev(monkeypatch):
    """RN-18: en pro el arranque falla si falta y NO nombra valores; en dev vale 200."""
    set_pro_env(monkeypatch, ASSISTANT_GLOBAL_DAILY_CAP=None)
    with pytest.raises(ValidationError, match="ASSISTANT_GLOBAL_DAILY_CAP"):
        make()
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.delenv("ASSISTANT_GLOBAL_DAILY_CAP", raising=False)
    assert make().assistant_global_cap == 200


def test_assistant_global_cap_zero_is_valid_and_negative_is_rejected(monkeypatch):
    set_pro_env(monkeypatch, ASSISTANT_GLOBAL_DAILY_CAP="0")
    assert make().assistant_global_cap == 0
    set_pro_env(monkeypatch, ASSISTANT_GLOBAL_DAILY_CAP="-1")
    with pytest.raises(ValidationError):
        make()


def test_assistant_and_pool_defaults_match_the_spec(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    s = make()
    assert (s.assistant_max_message_chars, s.assistant_max_history_messages) == (1000, 20)
    assert (s.assistant_max_output_tokens, s.assistant_request_timeout_s) == (800, 30)
    assert s.assistant_rate_limit_per_minute == 10 and s.assistant_daily_message_quota == 30
    assert (s.assistant_retrieval_top_k, s.assistant_min_similarity) == (5, 0.55)
    assert s.assistant_embedding_model == "gemini-embedding-001"
    assert s.assistant_embedding_dim == 768 and s.assistant_enabled is True
    assert (s.db_pool_size, s.db_max_overflow) == (3, 2)  # máx. 5 por proceso (spec 07a §8.1)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ASSISTANT_MAX_MESSAGE_CHARS", "0"),
        ("ASSISTANT_MAX_HISTORY_MESSAGES", "0"),
        ("ASSISTANT_MIN_SIMILARITY", "1.5"),
        ("ASSISTANT_EMBEDDING_DIM", "64"),
        ("ASSISTANT_AGENT_MAX_STEPS", "0"),
        ("ASSISTANT_AGENT_MAX_TOOL_CALLS", "21"),
        ("ASSISTANT_TOOL_TIMEOUT_S", "0"),
        ("ASSISTANT_TOOL_MAX_ITEMS", "0"),
        ("ASSISTANT_TOOL_MAX_RESULT_CHARS", "10"),
        ("DB_POOL_SIZE", "0"),
        ("DB_MAX_OVERFLOW", "-1"),
    ],
)
def test_assistant_and_pool_values_out_of_range_are_rejected(monkeypatch, name, value):
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        make()
