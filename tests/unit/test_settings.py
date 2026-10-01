import pytest
from pydantic import ValidationError

from moveeasy.infrastructure.config import Settings, get_settings


def make(**env) -> Settings:
    return Settings(_env_file=None, **env)


def test_defaults():
    s = make()
    assert s.app_env == "local"
    assert s.log_level == "INFO"
    assert s.allowed_origins == []
    assert s.app_version == "0.1.0"
    assert s.gemini_api_key is None


def test_reads_environment(monkeypatch):
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://a.example,https://b.example")
    s = make()
    assert s.app_env == "test"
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


def test_invalid_app_env_fails(monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    with pytest.raises(ValidationError):
        make()


def test_a2_production_with_wildcard_origin_fails(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    with pytest.raises(ValidationError, match="ALLOWED_ORIGINS"):
        make()


def test_wildcard_origin_allowed_outside_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    assert make().allowed_origins == ["*"]


def test_api_key_is_not_exposed_in_repr(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret")
    assert "super-secret" not in repr(make())


def test_a5_get_settings_is_cached():
    assert get_settings() is get_settings()
