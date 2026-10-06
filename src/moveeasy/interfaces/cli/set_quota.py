"""Fija o elimina el override de cuota de análisis de un usuario (spec 03b, RN-8, RN-9).

    python -m moveeasy.interfaces.cli.set_quota --email <email> --limit <n>     (0..1000)
    python -m moveeasy.interfaces.cli.set_quota --email <email> --clear
    python -m moveeasy.interfaces.cli.set_quota --email <email> --limit <n> --kind assistant

`--kind assistant` (spec 07a, RN-18) fija la cuota propia del chat; por defecto `analysis`.

`make set-quota` lo ejecuta en local; en producción lo ejecuta un Cloud Run Job de administración
con la misma imagen y solo los secretos de BD (no recibe JWT_SECRET ni la clave de Gemini). Sin
endpoints HTTP: el acceso a este comando es el acceso a la cuenta de GCP. Resuelve el email a
`user_id` al ejecutarse; el privilegio se guarda por id. Es idempotente y nunca imprime ni
registra el email (los logs de un Job son visibles).
"""

import argparse
import asyncio
import sys

from sqlalchemy.ext.asyncio import async_sessionmaker

from moveeasy.application.errors import (
    InvalidQuotaOverrideError,
    StorageUnavailableError,
    UserNotFoundError,
)
from moveeasy.application.set_quota_override import QuotaOverrideChange, SetQuotaOverride
from moveeasy.domain.constants import MAX_QUOTA_OVERRIDE, MIN_QUOTA_OVERRIDE
from moveeasy.domain.exceptions import InvalidEmailError
from moveeasy.infrastructure.config import AdminSettings, ConfigurationError, get_admin_settings
from moveeasy.infrastructure.logging import configure_logging
from moveeasy.infrastructure.persistence.engine import create_engine
from moveeasy.infrastructure.persistence.repositories import SqlUserRepository
from moveeasy.interfaces.api.security_log import SecurityLog


async def _run(
    settings: AdminSettings, email: str, limit: int | None, kind: str
) -> QuotaOverrideChange:
    engine = create_engine(settings.url.get_secret_value())
    try:
        users = SqlUserRepository(async_sessionmaker(engine, expire_on_commit=False))
        return await SetQuotaOverride(users, SecurityLog()).execute(email, limit, kind)
    finally:
        await engine.dispose()


def set_quota(
    settings: AdminSettings, email: str, limit: int | None, kind: str = "analysis"
) -> QuotaOverrideChange:
    """`limit=None` elimina el override. Lanza los errores de `SetQuotaOverride`."""
    return asyncio.run(_run(settings, email, limit, kind))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="set-quota", description="Fija o elimina el override de cuota diaria de análisis."
    )
    parser.add_argument("--email", required=True, help="email del usuario (se resuelve a su id)")
    parser.add_argument(
        "--kind",
        choices=("analysis", "assistant"),
        default="analysis",
        help="tipo de cuota: análisis de fotos (por defecto) o mensajes del asistente",
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument(
        "--limit", type=int, help=f"cuota diaria ({MIN_QUOTA_OVERRIDE}..{MAX_QUOTA_OVERRIDE})"
    )
    action.add_argument("--clear", action="store_true", help="elimina el override")
    return parser


def _fail(message: str) -> "SystemExit":
    print(f"set-quota: {message}", file=sys.stderr)
    return SystemExit(1)


def main(argv: list[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    limit = None if args.clear else args.limit
    configure_logging("INFO", json_format=True)
    try:
        change = set_quota(get_admin_settings(), args.email, limit, args.kind)
    except ConfigurationError as exc:
        raise _fail(str(exc)) from None
    except InvalidQuotaOverrideError:
        raise _fail(
            f"el límite debe estar entre {MIN_QUOTA_OVERRIDE} y {MAX_QUOTA_OVERRIDE}"
        ) from None
    except InvalidEmailError:
        raise _fail("el email no es válido") from None
    except UserNotFoundError:
        raise _fail("no existe ningún usuario con ese email (no se ha cambiado nada)") from None
    except StorageUnavailableError:
        raise _fail("no se pudo acceder a la base de datos") from None
    previous = "ninguno" if change.previous is None else change.previous
    new = "eliminado (usa el valor por defecto)" if change.new is None else change.new
    label = (
        "Override de cuota" if change.kind == "analysis" else f"Override de cuota ({change.kind})"
    )
    print(f"{label} del usuario {change.user_id}: anterior={previous}, nuevo={new}")
    raise SystemExit(0)


if __name__ == "__main__":
    main()
