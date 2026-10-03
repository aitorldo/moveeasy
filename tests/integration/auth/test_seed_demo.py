"""`make seed-demo` (spec 03, RN-18/CA-12): usuario de prueba SOLO en dev."""

import pytest
from pydantic import SecretStr

from moveeasy.interfaces.cli.seed_demo import (
    DEMO_EMAIL,
    DEMO_PASSWORD,
    SeedError,
    SeedNotAllowedError,
    seed_demo,
)
from tests.integration.auth.conftest import auth_settings, login
from tests.settings_helpers import pro_settings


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
    assert n == 1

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
