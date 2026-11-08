"""Siembra los usuarios de prueba: `python -m moveeasy.interfaces.cli.seed_demo` (`make seed-demo`).

SOLO en dev. En pro el comando se niega y no toca la BD: ninguno de los usuarios de prueba existe
nunca. La contraseña es pública a propósito (está en el README): protege solo una BD local de
desarrollo. Es idempotente: no duplica usuarios ni el inventario.

Spec 06 §12: el usuario demo recibe una mudanza con dos habitaciones, objetos delicados y uno por
revisar; un SEGUNDO usuario sirve para probar el acceso cruzado (cada uno solo ve lo suyo).
"""

import asyncio
import os
import secrets
import sys
from decimal import Decimal
from uuid import UUID

from moveeasy.application.errors import EmailAlreadyRegisteredError
from moveeasy.application.inventory import (
    AddItem,
    AddItemCommand,
    CreateMove,
    CreateRoom,
    ImportAnalysisProposal,
    InventoryLimits,
    ProposalItem,
)
from moveeasy.application.register_user import RegisterUser
from moveeasy.domain.enums import ImportMode, RoomType
from moveeasy.domain.inventory import Dimensions
from moveeasy.domain.volume import VolumePolicy
from moveeasy.infrastructure.config import ConfigurationError, Settings, get_settings
from moveeasy.interfaces.api.composition import Adapters, build_adapters

DEMO_EMAIL = "demo@moveeasy.dev"
DEMO_EMAIL_2 = "demo2@moveeasy.dev"  # segundo usuario: casos de acceso cruzado
DEMO_PASSWORD_ENV = "MOVEEASY_DEMO_PASSWORD"  # noqa: S105 - nombre de la variable, no un secreto


def _demo_password() -> str:
    """`MOVEEASY_DEMO_PASSWORD` si existe; si no, una aleatoria que `main` muestra por pantalla."""
    return os.environ.get(DEMO_PASSWORD_ENV) or secrets.token_urlsafe(18)


DEMO_PASSWORD = _demo_password()


class SeedError(Exception):
    pass


class SeedNotAllowedError(SeedError):
    pass


async def _register(register: RegisterUser, email: str) -> tuple[str, UUID | None]:
    try:
        user = await register.execute(email, DEMO_PASSWORD)
    except EmailAlreadyRegisteredError:
        return "exists", None
    return "created", user.id


async def _seed_inventory(adapters: Adapters, owner: UUID, *, small: bool = False) -> None:
    """Una mudanza con dos habitaciones, objetos delicados y uno por revisar (o una mínima)."""
    limits = InventoryLimits(max_moves=5, max_rooms_per_move=30, max_items_per_room=300)
    clock, ids = adapters.clock, adapters.id_generator
    catalog, policy = adapters.catalog_repository, VolumePolicy()
    move = await CreateMove(adapters.move_repository, clock, ids, limits).execute(
        owner, "Mi mudanza de prueba" if not small else "Mudanza del segundo usuario", None
    )
    create_room = CreateRoom(adapters.room_repository, clock, ids, limits)
    add = AddItem(adapters.item_repository, catalog, clock, ids, limits, policy)
    importer = ImportAnalysisProposal(adapters.item_repository, catalog, clock, ids, limits, policy)
    living = await create_room.execute(owner, move.id, "Salón", RoomType.SALON)
    await add.execute(AddItemCommand(owner, living.id, "silla", None, 4))
    if small:
        return
    kitchen = await create_room.execute(owner, move.id, "Cocina", RoomType.COCINA)
    await add.execute(AddItemCommand(owner, living.id, "vaso_copa", None, 6))  # delicado
    await add.execute(AddItemCommand(owner, kitchen.id, "vajilla_juego", None, 1))  # delicado
    await add.execute(AddItemCommand(owner, kitchen.id, "frigorifico", None, 1))
    sculpture = Dimensions(Decimal(25), Decimal(25), Decimal(40))
    await importer.execute(
        owner,
        living.id,
        ImportMode.ADD,
        [
            ProposalItem("libros_estanteria", "Libros del salón", 90, approximate=True),
            ProposalItem("cuadro_pequeno", "Cuadro enmarcado", 1),
            # sin catalogar y con medidas: queda pendiente de revisión (needs_review)
            ProposalItem(
                None,
                "Escultura de hierro",
                1,
                dimensions=sculpture,
            ),
        ],
    )


async def _seed(settings: Settings) -> str:
    adapters = build_adapters(settings)
    try:
        register = RegisterUser(
            adapters.user_repository,
            adapters.password_hasher,
            adapters.clock,
            adapters.id_generator,
        )
        outcome, demo_id = await _register(register, DEMO_EMAIL)
        _, other_id = await _register(register, DEMO_EMAIL_2)
        # El inventario solo se siembra con el usuario recién creado: así es idempotente
        if demo_id is not None:
            await _seed_inventory(adapters, demo_id)
        if other_id is not None:
            await _seed_inventory(adapters, other_id, small=True)
        return outcome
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
    print(f"Segundo usuario (acceso cruzado): {DEMO_EMAIL_2} / {DEMO_PASSWORD}")
    if DEMO_PASSWORD_ENV not in os.environ:
        print(
            "Contraseña generada en esta ejecución. Si el usuario ya existía, conserva la de la "
            f"primera vez; para fijarla, exporta {DEMO_PASSWORD_ENV} antes de `make seed-demo`."
        )


if __name__ == "__main__":
    main()
