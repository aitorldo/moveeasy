"""Siembra el usuario de prueba: `python -m moveeasy.interfaces.cli.seed_demo` (`make seed-demo`).

SOLO en dev. En pro el comando se niega y no toca la BD: el usuario de prueba no existe nunca.
La contraseña es pública a propósito (está en el README): protege solo una BD local de desarrollo.
"""

import asyncio
import sys

from moveeasy.application.errors import EmailAlreadyRegisteredError
from moveeasy.application.register_user import RegisterUser
from moveeasy.infrastructure.config import ConfigurationError, Settings, get_settings
from moveeasy.interfaces.api.composition import build_adapters

DEMO_EMAIL = "demo@moveeasy.dev"
DEMO_PASSWORD = "Demo-Mudanza-2026"  # noqa: S105 - usuario de prueba de dev, documentado


class SeedError(Exception):
    pass


class SeedNotAllowedError(SeedError):
    pass


async def _seed(settings: Settings) -> str:
    adapters = build_adapters(settings)
    try:
        register = RegisterUser(
            adapters.user_repository,
            adapters.password_hasher,
            adapters.clock,
            adapters.id_generator,
        )
        try:
            await register.execute(DEMO_EMAIL, DEMO_PASSWORD)
        except EmailAlreadyRegisteredError:
            return "exists"
        return "created"
    finally:
        await adapters.dispose()


def seed_demo(settings: Settings) -> str:
    """Devuelve `created` o `exists` (idempotente)."""
    if not settings.demo_seed_allowed:
        raise SeedNotAllowedError("seed-demo solo se puede ejecutar en dev")
    if settings.database_url is None:
        raise SeedError("DATABASE_URL: falta (obligatoria para sembrar el usuario de prueba)")
    return asyncio.run(_seed(settings))


def main() -> None:
    try:
        outcome = seed_demo(get_settings())
    except (SeedError, ConfigurationError) as exc:
        print(f"seed-demo: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    print(f"Usuario de prueba {outcome}: {DEMO_EMAIL} / {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
