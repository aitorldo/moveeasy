"""Spec 05a RN-5: clasificación de fallos de conexión sin mostrar mensajes del servidor."""

import errno
import socket
import ssl

import asyncpg
import pytest

from moveeasy.infrastructure.persistence.db_errors import (
    AUTH,
    DNS,
    OTHER,
    TLS,
    UNREACHABLE,
    classify_connection_error,
    describe_failure,
)


def wrapped(inner):
    """Como SQLAlchemy: la causa real va en `__cause__`."""
    outer = RuntimeError("(sqlalchemy) postgresql://u:SECRET@host/db")
    outer.__cause__ = inner
    return outer


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (socket.gaierror(-2, "Name or service not known"), DNS),
        (ConnectionRefusedError(errno.ECONNREFUSED, "refused"), UNREACHABLE),
        (OSError(errno.ENETUNREACH, "Network is unreachable"), UNREACHABLE),
        (TimeoutError(), UNREACHABLE),
        (TimeoutError(), UNREACHABLE),
        (ssl.SSLError(1, "handshake failure"), TLS),
        (ConnectionError("PostgreSQL server at host rejected SSL upgrade"), TLS),
        (asyncpg.InvalidPasswordError("password authentication failed for user x"), AUTH),
        (asyncpg.InvalidAuthorizationSpecificationError("no pg_hba.conf entry"), AUTH),
        (ValueError("otra cosa"), OTHER),
    ],
)
def test_connection_failure_classification(exc, expected):
    assert classify_connection_error(exc) == expected
    assert classify_connection_error(wrapped(exc)) == expected  # también envuelta


def test_description_never_contains_the_exception_message():
    category, hint = describe_failure(wrapped(socket.gaierror(-2, "db.SECRETHOST.supabase.co")))
    assert category == DNS
    assert "SECRET" not in hint and "supabase" not in hint


def test_sqlstate_with_hint_is_reported_without_the_message():
    inner = asyncpg.InsufficientPrivilegeError("permission denied for extension SECRETNAME")
    category, hint = describe_failure(wrapped(inner))
    assert category == "SQLSTATE_42501" and "vector" in hint
    assert "SECRETNAME" not in hint
