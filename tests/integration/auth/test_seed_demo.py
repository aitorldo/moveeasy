"""`make seed-demo` (spec 03, RN-18/CA-12): usuario de prueba SOLO en dev."""

import pytest
from pydantic import SecretStr

from moveeasy.interfaces.cli.seed_demo import (
    DEMO_EMAIL,
    DEMO_EMAIL_2,
    DEMO_PASSWORD,
    SeedError,
    SeedNotAllowedError,
    seed_demo,
)
from tests.integration.auth.conftest import auth_settings, login
from tests.settings_helpers import pro_settings

MOVES = (
    "SELECT count(*) FROM moveeasy.moves t JOIN moveeasy.users u ON u.id = t.owner_id "
    "WHERE u.email = :e"
)
ROOMS = (
    "SELECT count(*) FROM moveeasy.rooms t JOIN moveeasy.users u ON u.id = t.owner_id "
    "WHERE u.email = :e"
)
FRAGILE = (
    "SELECT count(*) FROM moveeasy.room_items t JOIN moveeasy.users u ON u.id = t.owner_id "
    "WHERE u.email = :e AND t.fragile"
)
PENDING = (
    "SELECT count(*) FROM moveeasy.room_items t JOIN moveeasy.users u ON u.id = t.owner_id "
    "WHERE u.email = :e AND t.status = 'needs_review'"
)


def test_seed_demo_refuses_to_run_in_pro_and_creates_nothing():
    with pytest.raises(SeedNotAllowedError):
        seed_demo(pro_settings())  # ni siquiera llega a conectar con la BD


@pytest.mark.anyio
async def test_seed_demo_creates_a_loginable_user_and_is_idempotent(database_url, make_env, engine):
    # seed_demo usa su propio bucle (es un comando): se ejecuta fuera del bucle del test
    import asyncio

    from sqlalchemy import text

    settings = auth_settings(database_url)
    assert await asyncio.to_thread(seed_demo, settings) == "created"
    assert await asyncio.to_thread(seed_demo, settings) == "exists"  # segunda vez: no duplica
    async with engine.connect() as conn:
        n = (await conn.execute(text("SELECT count(*) FROM moveeasy.users"))).scalar_one()
    assert n == 2  # el usuario de prueba y el segundo (acceso cruzado)

    env = make_env()
    async with env.client() as c:
        r = await login(c, DEMO_EMAIL, DEMO_PASSWORD)
    assert r.status_code == 200


def test_the_demo_password_passes_the_password_policy():
    from moveeasy.domain.password import PasswordPolicy
    from moveeasy.domain.user import Email

    PasswordPolicy().validate(DEMO_PASSWORD, Email(DEMO_EMAIL))


def test_seed_demo_needs_a_database(monkeypatch):
    from moveeasy.infrastructure.config import Settings

    with pytest.raises(SeedError):  # sin DATABASE_URL no hay dónde sembrar
        seed_demo(Settings(_env_file=None, app_env="dev", jwt_secret=SecretStr("k" * 40)))


@pytest.mark.anyio
async def test_seed_demo_creates_the_inventory_once_and_a_second_user_with_its_own_data(
    database_url, make_env, engine
):
    import asyncio

    from sqlalchemy import text

    settings = auth_settings(database_url)
    await asyncio.to_thread(seed_demo, settings)
    await asyncio.to_thread(seed_demo, settings)  # idempotente: no duplica nada

    async def count(sql: str, **params) -> int:
        async with engine.connect() as conn:
            return (await conn.execute(text(sql), params)).scalar_one()

    assert await count(MOVES, e=DEMO_EMAIL) == 1
    assert await count(ROOMS, e=DEMO_EMAIL) == 2
    assert await count(FRAGILE, e=DEMO_EMAIL) >= 2
    assert await count(PENDING, e=DEMO_EMAIL) == 1
    assert await count(MOVES, e=DEMO_EMAIL_2) == 1

    # Acceso cruzado: cada usuario solo ve lo suyo y el segundo puede iniciar sesión
    env = make_env()
    async with env.client() as c1, env.client() as c2:
        t1 = (await login(c1, DEMO_EMAIL, DEMO_PASSWORD)).json()["access_token"]
        t2 = (await login(c2, DEMO_EMAIL_2, DEMO_PASSWORD)).json()["access_token"]
        mine = (await c1.get("/api/v1/moves", headers={"Authorization": f"Bearer {t1}"})).json()
        theirs = (await c2.get("/api/v1/moves", headers={"Authorization": f"Bearer {t2}"})).json()
        assert len(mine) == len(theirs) == 1 and mine[0]["id"] != theirs[0]["id"]
        crossed = await c2.get(
            f"/api/v1/moves/{mine[0]['id']}", headers={"Authorization": f"Bearer {t2}"}
        )
        assert crossed.status_code == 404


def test_seed_demo_in_pro_never_creates_any_of_the_demo_users():
    with pytest.raises(SeedNotAllowedError):
        seed_demo(pro_settings())  # ni el usuario demo ni el segundo ni su inventario
