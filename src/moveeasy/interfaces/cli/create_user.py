"""Alta de un usuario por el operador (spec 03c §7).

    python -m moveeasy.interfaces.cli.create_user --email <email> [--daily-quota <0..1000>]
    make create-user EMAIL=<email> [QUOTA=<0..1000>]        (dev)
    make create-user-pro EMAIL=<email> [QUOTA=<0..1000>]    (pro contra Supabase, confirmación)

No pasa por el endpoint público ni por el captcha: reutiliza `RegisterUser` (misma política de
contraseñas, normalización y hash que el registro de la API) y, si se pide cuota, `SetQuotaOverride`
de 03b. Funciona con el registro `closed`. Sin SQL directo.

La contraseña NUNCA va por argumentos (quedaría en el historial y en `ps`): se pide por prompt
oculto (dos veces) o, sin terminal, por `MOVEEASY_NEW_USER_PASSWORD`. Ni ella ni el hash se
imprimen ni se registran. En pro hay que escribir `pro` para confirmar (o `--yes`).
"""

import argparse
import asyncio
import getpass
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import async_sessionmaker

from moveeasy.application.errors import (
    EmailAlreadyRegisteredError,
    InvalidQuotaOverrideError,
    StorageUnavailableError,
)
from moveeasy.application.ports import PasswordHasher, UserRepository
from moveeasy.application.register_user import RegisterUser
from moveeasy.application.set_quota_override import SetQuotaOverride
from moveeasy.domain.constants import MAX_QUOTA_OVERRIDE, MIN_QUOTA_OVERRIDE
from moveeasy.domain.enums import WeakPasswordReason
from moveeasy.domain.exceptions import InvalidEmailError, WeakPasswordError
from moveeasy.infrastructure.config import (
    ConfigurationError,
    CreateUserSettings,
    get_create_user_settings,
)
from moveeasy.infrastructure.logging import configure_logging
from moveeasy.infrastructure.persistence.engine import create_engine
from moveeasy.infrastructure.persistence.repositories import SqlUserRepository
from moveeasy.infrastructure.security.argon2_hasher import Argon2PasswordHasher
from moveeasy.infrastructure.system import SystemClock, UuidGenerator
from moveeasy.interfaces.api.security_log import SecurityLog

PASSWORD_ENV = "MOVEEASY_NEW_USER_PASSWORD"  # noqa: S105 - nombre de la variable, no un secreto
PRO_CONFIRMATION = "pro"

_WEAK_MESSAGES = {
    WeakPasswordReason.TOO_SHORT: "la contraseña es demasiado corta (mínimo 12 caracteres)",
    WeakPasswordReason.TOO_LONG: "la contraseña es demasiado larga (máximo 128 caracteres)",
    WeakPasswordReason.BLANK: "la contraseña no puede estar en blanco",
    WeakPasswordReason.EQUALS_EMAIL: "la contraseña no puede ser igual al email",
    WeakPasswordReason.COMMON: "la contraseña es demasiado común",
}


@dataclass(frozen=True)
class CreatedUser:
    user_id: UUID
    email: str
    daily_quota: int | None  # None = cuota por defecto del entorno


async def create(
    users: UserRepository,
    hasher: PasswordHasher,
    log: SecurityLog,
    email: str,
    password: str,
    daily_quota: int | None,
) -> CreatedUser:
    """Errores: `InvalidEmailError`, `WeakPasswordError`, `EmailAlreadyRegisteredError`,
    `InvalidQuotaOverrideError`. La cuota se valida ANTES de crear nada."""
    if daily_quota is not None and not MIN_QUOTA_OVERRIDE <= daily_quota <= MAX_QUOTA_OVERRIDE:
        raise InvalidQuotaOverrideError("Cuota fuera de rango")
    user = await RegisterUser(users, hasher, SystemClock(), UuidGenerator()).execute(
        email, password
    )
    log.registered(user.id, "cli")
    if daily_quota is not None:
        await SetQuotaOverride(users, log).execute(user.email.value, daily_quota)
    return CreatedUser(user.id, user.email.value, daily_quota)


async def _run(
    settings: CreateUserSettings, email: str, password: str, daily_quota: int | None
) -> CreatedUser:
    engine = create_engine(settings.url.get_secret_value())
    try:
        users = SqlUserRepository(async_sessionmaker(engine, expire_on_commit=False))
        hasher = Argon2PasswordHasher(
            time_cost=settings.argon2_time_cost,
            memory_cost_kib=settings.argon2_memory_cost_kib,
            parallelism=settings.argon2_parallelism,
        )
        return await create(users, hasher, SecurityLog(), email, password, daily_quota)
    finally:
        await engine.dispose()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="create-user",
        description="Crea un usuario (funciona con el registro cerrado). "
        f"La contraseña se pide por prompt oculto o por {PASSWORD_ENV}; nunca como argumento.",
    )
    parser.add_argument("--email", required=True, help="email del nuevo usuario")
    parser.add_argument(
        "--daily-quota",
        type=int,
        help=f"cuota diaria de análisis propia ({MIN_QUOTA_OVERRIDE}..{MAX_QUOTA_OVERRIDE}); "
        "sin ella, la cuota por defecto",
    )
    parser.add_argument(
        "--environment",
        choices=("dev", "pro"),
        default="dev",
        help="entorno destino (lo fija el Makefile); en pro pide confirmación",
    )
    parser.add_argument("--yes", action="store_true", help="omite la confirmación en pro")
    return parser


def _fail(message: str) -> "SystemExit":
    print(f"create-user: {message}", file=sys.stderr)
    return SystemExit(1)


def _read_password(prompt: Callable[[str], str] | None = None) -> str:
    """Variable de entorno (uso no interactivo) o prompt oculto dos veces."""
    from_env = os.environ.pop(PASSWORD_ENV, "")  # se retira del entorno del proceso
    if from_env:
        return from_env
    if not sys.stdin.isatty():
        raise _fail(f"sin terminal: define {PASSWORD_ENV} para indicar la contraseña")
    prompt = prompt or getpass.getpass
    first = prompt("Contraseña (no se muestra): ")
    if first != prompt("Repite la contraseña: "):
        raise _fail("las contraseñas no coinciden")
    return first


def _confirm_pro(read: Callable[[str], str] | None = None) -> None:
    read = read or input
    print("Vas a crear un usuario en el entorno PRO (base de datos real).", file=sys.stderr)
    if read(f"Escribe '{PRO_CONFIRMATION}' para confirmar: ").strip() != PRO_CONFIRMATION:
        raise _fail("confirmación incorrecta: no se ha creado nada")


def main(argv: list[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    if args.environment == "pro" and not args.yes:
        _confirm_pro()
    if args.daily_quota is not None and not (
        MIN_QUOTA_OVERRIDE <= args.daily_quota <= MAX_QUOTA_OVERRIDE
    ):
        raise _fail(f"la cuota debe estar entre {MIN_QUOTA_OVERRIDE} y {MAX_QUOTA_OVERRIDE}")
    password = _read_password()
    configure_logging("INFO", json_format=True)
    try:
        created = asyncio.run(
            _run(get_create_user_settings(), args.email, password, args.daily_quota)
        )
    except ConfigurationError as exc:
        raise _fail(str(exc)) from None
    except InvalidEmailError:
        raise _fail("el email no es válido") from None
    except WeakPasswordError as exc:
        raise _fail(_WEAK_MESSAGES.get(exc.reason, "la contraseña no cumple la política")) from None
    except EmailAlreadyRegisteredError:
        raise _fail("ya existe un usuario con ese email (no se ha cambiado nada)") from None
    except InvalidQuotaOverrideError:
        raise _fail(
            f"la cuota debe estar entre {MIN_QUOTA_OVERRIDE} y {MAX_QUOTA_OVERRIDE}"
        ) from None
    except StorageUnavailableError:
        raise _fail("no se pudo acceder a la base de datos") from None
    quota = (
        "cuota por defecto del entorno"
        if created.daily_quota is None
        else f"cuota diaria propia: {created.daily_quota}"
    )
    print(f"Usuario creado: {created.email} (id {created.user_id}), {quota}")
    raise SystemExit(0)


if __name__ == "__main__":
    main()
