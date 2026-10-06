"""IngestSettings y máscaras del destino (spec 07a D10)."""

import pytest

from moveeasy.infrastructure.config import ConfigurationError, get_ingest_settings
from moveeasy.infrastructure.persistence.check import mask_host, mask_target, mask_user

POOLER = (
    "postgresql://postgres.abcdefgh:S3cret-pw@aws-0-eu-west-1.pooler.supabase.com:5432/postgres"
)


def test_the_defaults_are_dev_with_the_documented_model(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@db-dev:5432/moveeasy")
    monkeypatch.delenv("APP_ENV", raising=False)
    settings = get_ingest_settings()
    assert (
        settings.app_env == "dev" and settings.assistant_embedding_model == "gemini-embedding-001"
    )
    assert settings.assistant_embedding_dim == 768


def test_pro_requires_the_gemini_key_naming_only_the_variable(monkeypatch):
    monkeypatch.setenv("APP_ENV", "pro")
    monkeypatch.setenv("DATABASE_URL", POOLER + "?sslmode=require")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ConfigurationError, match="GEMINI_API_KEY") as error:
        get_ingest_settings()
    assert "S3cret-pw" not in str(error.value)


def test_an_external_database_without_tls_is_rejected_without_echoing_the_url(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", POOLER)  # sin sslmode
    with pytest.raises(ConfigurationError, match="se exige TLS") as error:
        get_ingest_settings()
    assert "S3cret-pw" not in str(error.value) and "supabase.com" not in str(error.value)


def test_the_database_url_is_required(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ConfigurationError, match="DATABASE_URL"):
        get_ingest_settings().url  # noqa: B018


# --- Máscaras ---------------------------------------------------------------------------------


def test_the_managed_host_and_project_reference_are_masked():
    assert mask_host("aws-0-eu-west-1.pooler.supabase.com") == "aws***.pooler.supabase.com"
    assert mask_host("db-pro") == "db-pro" and mask_host("127.0.0.1") == "127.0.0.1"
    assert mask_host("ab.example.com") == "***.example.com" and mask_host(None) == ""
    assert mask_user("postgres.abcdefgh") == "postgres.***" and mask_user("moveeasy") == "moveeasy"


def test_the_target_never_contains_the_password_or_the_project_reference():
    target = mask_target(POOLER)
    assert target == "host=aws***.pooler.supabase.com port=5432 db=postgres user=postgres.***"
    assert "S3cret-pw" not in target and "abcdefgh" not in target
