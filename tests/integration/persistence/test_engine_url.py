"""Conversión de DATABASE_URL (postgresql://) al motor async (spec 03 §7, deployment §14)."""

from moveeasy.infrastructure.persistence.engine import to_async_url


def test_scheme_is_converted_to_asyncpg_and_password_kept():
    url = to_async_url("postgresql://u:p%40ss@db.example.com:5432/moveeasy")
    assert url.drivername == "postgresql+asyncpg"
    assert url.password == "p@ss"  # noqa: S105 - valor de prueba
    assert url.host == "db.example.com" and url.database == "moveeasy"


def test_postgres_scheme_alias_is_accepted():
    assert to_async_url("postgres://u:p@h/db").drivername == "postgresql+asyncpg"


def test_sslmode_is_translated_to_ssl():
    # asyncpg no entiende `sslmode`; Supabase exige TLS (`?sslmode=require`)
    url = to_async_url("postgresql://u:p@h/db?sslmode=require")
    assert "sslmode" not in url.query
    assert url.query["ssl"] == "require"


def test_ssl_param_is_untouched_when_present():
    assert to_async_url("postgresql://u:p@h/db?ssl=disable").query["ssl"] == "disable"
