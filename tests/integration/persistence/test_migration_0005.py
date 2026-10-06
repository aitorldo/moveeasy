"""Migración 0005 (spec 07a RN-18): `users.assistant_quota_override`, aditiva y con CHECK >= 0."""

import asyncio

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.integration.persistence.test_inventory_migration import _config

pytestmark = pytest.mark.anyio


async def test_the_column_exists_is_nullable_and_rejects_negative_values(engine):
    async with engine.connect() as conn:
        nullable = (
            await conn.execute(
                text(
                    "SELECT is_nullable FROM information_schema.columns WHERE "
                    "table_schema='moveeasy' AND table_name='users' "
                    "AND column_name='assistant_quota_override'"
                )
            )
        ).scalar_one()
    assert nullable == "YES"
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO moveeasy.users (id, email, password_hash, is_active, created_at, "
                    "updated_at, assistant_quota_override) VALUES "
                    "(gen_random_uuid(), 'neg@example.com', 'x', true, now(), now(), -1)"
                )
            )


async def test_the_migration_is_additive_the_previous_code_still_inserts_users(
    engine, database_url
):
    """Un usuario creado sin conocer la columna nueva queda con NULL (cuota por defecto)."""
    config = _config(database_url)
    await asyncio.to_thread(command.downgrade, config, "0004")
    await asyncio.to_thread(command.upgrade, config, "head")
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO moveeasy.users (id, email, password_hash, is_active, created_at, "
                "updated_at) VALUES (gen_random_uuid(), 'old@example.com', 'x', true, now(), now())"
            )
        )
        value = (
            await conn.execute(
                text(
                    "SELECT assistant_quota_override FROM moveeasy.users "
                    "WHERE email = 'old@example.com'"
                )
            )
        ).scalar_one()
    assert value is None
