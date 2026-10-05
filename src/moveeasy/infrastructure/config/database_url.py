"""Reglas de las URLs de BD (spec 05a): TLS obligatorio fuera del Postgres local, contraseña
codificada y puerto del pooler de transacciones. Funciones puras: ningún mensaje lleva la URL."""

from urllib.parse import urlsplit

# Postgres del propio compose: el único destino que puede ir sin TLS (red interna de Docker o host).
LOCAL_HOSTS = frozenset({"db-dev", "db-pro", "localhost", "127.0.0.1", "::1"})
TLS_MODES = frozenset({"require", "verify-ca", "verify-full"})
TRANSACTION_POOLER_PORT = 6543

ENCODING_HINT = (
    'codifica la contraseña en URL: python3 -c "import urllib.parse,getpass; '
    "print(urllib.parse.quote(getpass.getpass(), safe=''))\""
)


def _parts(var: str, value: str):  # noqa: ANN202 - SplitResult
    try:
        parts = urlsplit(value)
        port = parts.port  # ValueError si no es un número
    except ValueError:
        port = -1
        parts = None
    invalid = (
        parts is None
        or port == -1
        or not parts.hostname
        or parts.netloc.count("@") > 1
        or parts.fragment != ""
        or "@" in parts.path
    )
    if invalid:
        raise ValueError(
            f"{var}: la URL no es válida; si la contraseña lleva @ / # ? : o %, {ENCODING_HINT}"
        )
    return parts


def check_database_url(
    var: str, value: str, *, require_tls: bool, forbid_transaction_port: bool = False
) -> None:
    """Lanza ValueError (mensaje con el nombre de la variable, nunca su valor)."""
    parts = _parts(var, value)
    host = (parts.hostname or "").lower()
    if forbid_transaction_port and parts.port == TRANSACTION_POOLER_PORT:
        raise ValueError(
            f"{var}: el puerto {TRANSACTION_POOLER_PORT} es el pooler de transacciones y no vale "
            "para migraciones; usa el session pooler (5432) o la conexión directa"
        )
    if require_tls and host not in LOCAL_HOSTS and tls_mode(value) not in TLS_MODES:
        raise ValueError(
            f"{var}: se exige TLS (sslmode=require) para hosts que no son el Postgres local"
        )


def tls_mode(value: str) -> str | None:
    """`sslmode` (o `ssl`) de la URL en minúsculas; None si no se indica."""
    query = urlsplit(value).query
    found: dict[str, str] = {}
    for pair in query.split("&"):
        key, _, val = pair.partition("=")
        if key in ("sslmode", "ssl") and val:
            found.setdefault(key, val.lower())
    return found.get("sslmode") or found.get("ssl")
