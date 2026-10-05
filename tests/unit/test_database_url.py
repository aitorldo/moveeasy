"""Spec 05a RN-1 a RN-4: TLS obligatorio fuera del Postgres local, contraseña codificada, pooler."""

import pytest

from moveeasy.infrastructure.config.database_url import check_database_url, tls_mode

POOLER = "aws-0-eu-west-1.pooler.supabase.com"
SECRET = "S3cr3t-P@ss/word#1"


def url(host=POOLER, port=5432, query="sslmode=require", password="pw"):  # noqa: S107
    suffix = f"?{query}" if query else ""
    return f"postgresql://postgres.abc:{password}@{host}:{port}/postgres{suffix}"


@pytest.mark.parametrize("mode", ["require", "verify-ca", "verify-full", "REQUIRE"])
def test_external_database_url_accepts_tls_modes(mode):
    """CA-3 (RN-1): los modos con TLS se aceptan."""
    check_database_url("DATABASE_URL", url(query=f"sslmode={mode}"), require_tls=True)


@pytest.mark.parametrize(
    "query", ["", "sslmode=disable", "sslmode=allow", "sslmode=prefer", "ssl=disable"]
)
def test_external_database_url_requires_tls_in_pro(query):
    """CA-3 (RN-1): sin TLS la app no arranca y el error nombra la variable."""
    with pytest.raises(ValueError, match="DATABASE_URL: se exige TLS"):
        check_database_url("DATABASE_URL", url(query=query), require_tls=True)


@pytest.mark.parametrize("host", ["db-pro", "db-dev", "localhost", "127.0.0.1"])
def test_local_compose_hosts_are_exempt_from_tls_requirement(host):
    """RN-1: el Postgres del compose no usa TLS."""
    check_database_url("DATABASE_URL", url(host=host, query=""), require_tls=True)


def test_tls_not_required_when_the_caller_does_not_ask_for_it():
    """RN-10: dev no exige TLS."""
    check_database_url("DATABASE_URL", url(query=""), require_tls=False)


def test_ssl_parameter_is_understood_like_sslmode():
    assert tls_mode(url(query="ssl=require")) == "require"
    assert tls_mode(url(query="")) is None


@pytest.mark.parametrize("password", ["p@ss", "p/ss", "p#ss", "p?ss", "a:b@c"])
def test_url_with_unencoded_special_characters_gives_encoding_hint_without_echo(password):
    """CA-4 (RN-2): contraseña sin codificar → error claro, sin eco de la URL ni la contraseña."""
    bad = f"postgresql://postgres.abc:{password}@{POOLER}:5432/postgres?sslmode=require"
    with pytest.raises(ValueError) as error:
        check_database_url("DATABASE_URL", bad, require_tls=True)
    message = str(error.value)
    assert "codifica la contraseña" in message and "DATABASE_URL" in message
    assert password not in message and POOLER not in message


def test_percent_encoded_password_is_accepted():
    """CA-4: la contraseña codificada funciona."""
    ok = url(password="S3cr3t-P%40ss%2Fword%231")
    check_database_url("DATABASE_URL", ok, require_tls=True)


def test_migrations_reject_transaction_pooler_port():
    """RN-3."""
    with pytest.raises(ValueError, match="MIGRATION_DATABASE_URL: el puerto 6543"):
        check_database_url(
            "MIGRATION_DATABASE_URL", url(port=6543), require_tls=True, forbid_transaction_port=True
        )
    check_database_url("DATABASE_URL", url(port=6543), require_tls=True)  # el runtime sí puede


def test_configuration_errors_never_contain_the_url_or_password():
    """RN-4, CA-9."""
    bad_urls = (
        url(query="", password=SECRET),
        url(password=SECRET),
        f"postgresql://u:{SECRET}@{POOLER}/x",
    )
    for bad in bad_urls:
        try:
            check_database_url("DATABASE_URL", bad, require_tls=True)
        except ValueError as exc:
            assert SECRET not in str(exc) and "S3cr3t" not in str(exc) and POOLER not in str(exc)
