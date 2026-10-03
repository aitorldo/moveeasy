"""Postgres real para los tests de integración (spec 03, paso 1).

`TEST_DATABASE_URL` apunta al servidor (cualquier base, p. ej. la de dev). La suite crea y borra
SU PROPIA base, `moveeasy_test`, y nunca toca otra. Sin la variable, los tests de BD se saltan en
local; en CI (`CI` definida) su ausencia es un fallo para que nunca se salten sin avisar.
`make test` la fija siempre.
"""

import asyncio
import os
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from uuid import uuid4

import asyncpg
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool

from moveeasy.domain.user import Email, User
from moveeasy.infrastructure.persistence.engine import create_engine
from moveeasy.infrastructure.persistence.migrate import upgrade_to_head

TEST_DB_NAME = "moveeasy_test"


@pytest.fixture(params=["asyncio"])
def anyio_backend(request):
    return request.param


def _admin_dsn(url: str) -> str:
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)


async def _recreate_database(admin_url: str) -> None:
    conn = await asyncpg.connect(_admin_dsn(admin_url))
    try:
        await conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB_NAME} WITH (FORCE)")
        await conn.execute(f"CREATE DATABASE {TEST_DB_NAME}")
    finally:
        await conn.close()


async def _drop_database(admin_url: str) -> None:
    conn = await asyncpg.connect(_admin_dsn(admin_url))
    try:
        await conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB_NAME} WITH (FORCE)")
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def database_url() -> str:
    """URL (postgresql://) de la base `moveeasy_test`, creada y migrada una vez por sesión."""
    admin_url = os.environ.get("TEST_DATABASE_URL")
    if not admin_url:
        if os.environ.get("CI"):
            pytest.fail(
                "TEST_DATABASE_URL es obligatoria en CI (tests de integración con Postgres)"
            )
        pytest.skip("TEST_DATABASE_URL no definida: tests con Postgres real omitidos")
    asyncio.run(_recreate_database(admin_url))
    test_url = make_url(admin_url).set(database=TEST_DB_NAME).render_as_string(hide_password=False)
    try:
        upgrade_to_head(test_url)
        yield test_url
    finally:
        asyncio.run(_drop_database(admin_url))


@pytest.fixture
async def engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    """Motor sin pool (un bucle de eventos por test) y tablas vacías."""
    eng = create_engine(database_url, poolclass=NullPool)
    async with eng.begin() as conn:
        await conn.execute(text("TRUNCATE moveeasy.users CASCADE"))
        await conn.execute(text("TRUNCATE moveeasy.global_usage_counters"))  # no cuelga de users
    try:
        yield eng
    finally:
        await eng.dispose()


@pytest.fixture
def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


NOW = datetime(2026, 10, 5, 12, 0, tzinfo=UTC)


@pytest.fixture
def make_user() -> Callable[..., User]:
    def _make(email: str | None = None, **kwargs) -> User:
        return User(
            id=kwargs.pop("id", uuid4()),
            email=Email(email or f"user-{uuid4().hex[:8]}@example.com"),
            password_hash=kwargs.pop("password_hash", "$argon2id$fake"),
            is_active=kwargs.pop("is_active", True),
            created_at=kwargs.pop("created_at", NOW),
            updated_at=kwargs.pop("updated_at", NOW),
        )

    return _make
