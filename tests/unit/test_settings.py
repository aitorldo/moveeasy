import pytest
from pydantic import ValidationError

from moveeasy.infrastructure.config import Settings, get_settings


def make(**env) -> Settings:
    return Settings(_env_file=None, **env)


def test_defaults():
    s = make()
    assert s.app_env == "dev"  # lo fija el conftest
    assert s.log_level == "INFO"
    assert s.allowed_origins == []
    assert s.app_version == "0.1.0"
    assert s.gemini_api_key is None


def test_reads_environment(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://a.example,https://b.example")
    s = make()
    assert s.app_env == "dev"
    assert s.log_level == "DEBUG"
    assert s.allowed_origins == ["https://a.example", "https://b.example"]


def test_empty_values_use_defaults(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "")
    monkeypatch.setenv("ALLOWED_ORIGINS", "")
    s = make()
    assert s.log_level == "INFO"
    assert s.allowed_origins == []


def test_invalid_log_level_fails(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "foo")
    with pytest.raises(ValidationError):
        make()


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


@pytest.mark.parametrize("value", ["dev", "pro"])
def test_valid_app_env_values(monkeypatch, value):
    monkeypatch.setenv("APP_ENV", value)
    assert make().app_env == value


def test_a2_pro_with_wildcard_origin_fails(monkeypatch):
    monkeypatch.setenv("APP_ENV", "pro")
    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    with pytest.raises(ValidationError, match="ALLOWED_ORIGINS"):
        make()


def test_wildcard_origin_allowed_in_dev(monkeypatch):
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    assert make().allowed_origins == ["*"]


def test_api_key_is_not_exposed_in_repr(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret")
    assert "super-secret" not in repr(make())


def test_a5_get_settings_is_cached():
    assert get_settings() is get_settings()


def test_gemini_vision_model_defaults_to_flash(monkeypatch):
    from moveeasy.infrastructure.config import Settings

    monkeypatch.delenv("GEMINI_VISION_MODEL", raising=False)
    assert Settings(_env_file=None).gemini_vision_model == "gemini-2.5-flash"


def test_gemini_vision_model_is_configurable_and_empty_uses_default(monkeypatch):
    from moveeasy.infrastructure.config import Settings

    monkeypatch.setenv("GEMINI_VISION_MODEL", "otro-modelo")
    assert Settings(_env_file=None).gemini_vision_model == "otro-modelo"
    monkeypatch.setenv("GEMINI_VISION_MODEL", "")
    assert Settings(_env_file=None).gemini_vision_model == "gemini-2.5-flash"


def test_api_limits_defaults(monkeypatch):
    from moveeasy.infrastructure.config import Settings

    for var in ("RATE_LIMIT_ANALYZE", "MAX_BODY_BYTES"):
        monkeypatch.delenv(var, raising=False)
    settings = Settings(_env_file=None)
    assert settings.rate_limit_analyze == "10/minute"
    assert settings.max_body_bytes == 11 * 1024 * 1024


def test_api_limits_are_configurable_and_validated(monkeypatch):
    import pytest

    from moveeasy.infrastructure.config import Settings

    monkeypatch.setenv("RATE_LIMIT_ANALYZE", "5/second")
    monkeypatch.setenv("MAX_BODY_BYTES", "2048")
    settings = Settings(_env_file=None)
    assert (settings.rate_limit_analyze, settings.max_body_bytes) == ("5/second", 2048)
    monkeypatch.setenv("RATE_LIMIT_ANALYZE", "muchas")
    with pytest.raises(ValueError):
        Settings(_env_file=None)
    monkeypatch.setenv("RATE_LIMIT_ANALYZE", "10/minute")
    monkeypatch.setenv("MAX_BODY_BYTES", "0")
    with pytest.raises(ValueError):
        Settings(_env_file=None)


def test_trusted_proxy_hops_defaults_to_zero_and_rejects_negative(monkeypatch):
    import pytest

    from moveeasy.infrastructure.config import Settings

    monkeypatch.delenv("TRUSTED_PROXY_HOPS", raising=False)
    assert Settings(_env_file=None).trusted_proxy_hops == 0
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    assert Settings(_env_file=None).trusted_proxy_hops == 1
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "-1")
    with pytest.raises(ValueError):
        Settings(_env_file=None)


def test_packing_limits_defaults_and_overrides(monkeypatch):
    import pytest

    from moveeasy.infrastructure.config import Settings

    for var in ("RATE_LIMIT_PACKING", "MAX_BODY_BYTES_PACKING"):
        monkeypatch.delenv(var, raising=False)
    settings = Settings(_env_file=None)
    assert settings.rate_limit_packing == "30/minute"
    assert settings.max_body_bytes_packing == 256 * 1024

    monkeypatch.setenv("RATE_LIMIT_PACKING", "5/second")
    monkeypatch.setenv("MAX_BODY_BYTES_PACKING", "4096")
    settings = Settings(_env_file=None)
    assert (settings.rate_limit_packing, settings.max_body_bytes_packing) == ("5/second", 4096)

    monkeypatch.setenv("RATE_LIMIT_PACKING", "muchas")
    with pytest.raises(ValueError):
        Settings(_env_file=None)
    monkeypatch.setenv("RATE_LIMIT_PACKING", "30/minute")
    monkeypatch.setenv("MAX_BODY_BYTES_PACKING", "0")
    with pytest.raises(ValueError):
        Settings(_env_file=None)
