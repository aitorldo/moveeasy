"""Clasificación de los fallos de conexión a la BD (spec 05a RN-5).

Devuelve solo una categoría y el NOMBRE de la excepción: nunca el mensaje del servidor ni del
driver (pueden llevar host, usuario o la URL). Sirve a `migrate`, `db-check` y al log de la sonda.
"""

import asyncio
import errno
import socket
import ssl

import asyncpg

DNS = "DNS"
UNREACHABLE = "UNREACHABLE"
TLS = "TLS"
AUTH = "AUTH"
OTHER = "OTHER"

HINTS = {
    DNS: "el host de la URL no se resuelve",
    UNREACHABLE: (
        "no se alcanza el servidor: red, puerto cerrado, IPv6 sin ruta (usa el session pooler en "
        "lugar de la conexión directa) o proyecto de Supabase en pausa"
    ),
    TLS: "falla TLS: el servidor debe aceptar sslmode=require",
    AUTH: "usuario o contraseña no válidos (¿contraseña sin codificar en la URL?)",
    OTHER: "error de base de datos (activa MIGRATION_VERBOSE=1 para ver el detalle)",
}

_UNREACHABLE_ERRNOS = {
    errno.ECONNREFUSED,
    errno.ENETUNREACH,
    errno.EHOSTUNREACH,
    errno.ETIMEDOUT,
    errno.ECONNRESET,
}


def _chain(exc: BaseException):
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        yield exc
        exc = exc.__cause__ or exc.__context__  # type: ignore[assignment]


def classify_connection_error(exc: BaseException) -> str:
    for item in _chain(exc):
        if isinstance(item, socket.gaierror):
            return DNS
        if isinstance(
            item,
            asyncpg.InvalidPasswordError | asyncpg.InvalidAuthorizationSpecificationError,
        ):
            return AUTH
        if isinstance(item, ssl.SSLError | ssl.CertificateError):
            return TLS
        text = str(item).lower()
        if isinstance(item, ConnectionError) and "ssl" in text:
            return TLS  # asyncpg: «server rejected SSL upgrade»
        if isinstance(item, TimeoutError | asyncio.TimeoutError | ConnectionRefusedError):
            return UNREACHABLE
        if isinstance(item, OSError) and item.errno in _UNREACHABLE_ERRNOS:
            return UNREACHABLE
        if "password authentication failed" in text:
            return AUTH
    return OTHER


# Códigos SQLSTATE (no secretos) con una pista útil: p. ej. al crear la extensión vector
SQLSTATE_HINTS = {
    "42501": "privilegios insuficientes (¿extensión vector? habilítala en Database > Extensions)",
    "58P01": "la extensión vector no está disponible en este servidor",
}


def sqlstate_of(exc: BaseException) -> str | None:
    for item in _chain(exc):
        code = getattr(item, "sqlstate", None)
        if isinstance(code, str):
            return code
    return None


def describe_failure(exc: BaseException) -> tuple[str, str]:
    """(categoría, pista) sin ningún dato de la excepción salvo su clasificación y su SQLSTATE."""
    category = classify_connection_error(exc)
    code = sqlstate_of(exc)
    if category == OTHER and code in SQLSTATE_HINTS:
        return f"SQLSTATE_{code}", SQLSTATE_HINTS[code]
    return category, HINTS[category]
