"""Migración 0004 (spec 05a RN-6 a RN-8): pgvector en `extensions` y RLS en toda tabla."""

import asyncio

import pytest
from alembic import command
from sqlalchemy import text

from moveeasy.infrastructure.persistence.check import head_revision
from moveeasy.infrastructure.persistence.migrate import upgrade_to_head
from tests.integration.persistence.test_inventory_migration import _config

pytestmark = pytest.mark.anyio

APP_TABLES = {
    "users",
    "refresh_tokens",
    "usage_counters",
    "global_usage_counters",
    "moves",
    "rooms",
    "room_items",
}


async def _scalar(engine, sql, **params):
    async with engine.connect() as conn:
        return (await conn.execute(text(sql), params)).scalar_one()


async def test_every_table_in_moveeasy_has_rls_after_upgrade_head(engine):
    """RN-7, RN-8, CA-5: ninguna tabla de `moveeasy` (ni `alembic_version`) queda sin RLS.

    Si una migración futura crea una tabla sin `ENABLE ROW LEVEL SECURITY`, este test falla."""
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT c.relname, c.relrowsecurity FROM pg_class c "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'moveeasy' AND c.relkind IN ('r', 'p')"
                )
            )
        ).all()
    by_name = dict(rows)
    assert APP_TABLES | {"alembic_version"} <= set(by_name)
    assert [name for name, rls in by_name.items() if not rls] == []


async def test_version_table_lives_in_moveeasy_and_public_is_untouched(engine):
    """RN-7, RN-9: la tabla de versiones ya está en `moveeasy`; nada nuevo en public."""
    assert (
        await _scalar(engine, "SELECT version_num FROM moveeasy.alembic_version") == head_revision()
    )
    assert (
        await _scalar(
            engine, "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename <> ''"
        )
        == 0
    )


async def test_migration_0004_creates_vector_extension_idempotently(engine, database_url):
    """RN-6, CA-2: la extensión queda en `extensions`; repetir la migración no cambia nada."""
    sql = (
        "SELECT n.nspname FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace "
        "WHERE e.extname = 'vector'"
    )
    assert await _scalar(engine, sql) == "extensions"
    config = _config(database_url)
    # Alembic usa su propio bucle de eventos: se ejecuta en otro hilo
    await asyncio.to_thread(command.downgrade, config, "0003")
    await asyncio.to_thread(command.upgrade, config, "head")  # con la extensión ya: no-op
    await asyncio.to_thread(upgrade_to_head, database_url)
    assert await _scalar(engine, sql) == "extensions"
    assert (
        await _scalar(engine, "SELECT version_num FROM moveeasy.alembic_version") == head_revision()
    )


async def test_pgvector_lives_in_extensions_schema_and_is_usable_with_qualified_names(engine):
    """RN-6: sin `search_path` especial se usa `extensions.vector` y el operador calificado."""
    async with engine.begin() as conn:
        await conn.execute(text("CREATE TEMP TABLE emb (id int, v extensions.vector(3))"))
        await conn.execute(text("INSERT INTO emb VALUES (1, '[1,2,3]'), (2, '[9,9,9]')"))
        nearest = (
            await conn.execute(
                text(
                    "SELECT id FROM emb "
                    "ORDER BY v OPERATOR(extensions.<->) CAST('[1,2,4]' AS extensions.vector) "
                    "LIMIT 1"
                )
            )
        ).scalar_one()
    assert nearest == 1
    # y sin calificar NO existe en el search_path por defecto (no se ha tocado)
    async with engine.connect() as conn:
        with pytest.raises(Exception, match="vector"):
            await conn.execute(text("SELECT '[1,2,3]'::vector"))


async def test_anon_and_authenticated_have_no_privileges_on_moveeasy(engine, database_url):
    """RN-7: con los roles de Supabase, la migración les quita todo, también por defecto."""
    async with engine.begin() as conn:
        for role in ("anon", "authenticated"):
            await conn.execute(
                text(
                    "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles "  # noqa: S608
                    f"WHERE rolname='{role}') THEN CREATE ROLE {role} NOLOGIN; END IF; END $$"
                )
            )
        await conn.execute(text("GRANT USAGE ON SCHEMA moveeasy TO anon, authenticated"))
        await conn.execute(text("GRANT SELECT ON moveeasy.users TO anon, authenticated"))
    try:
        config = _config(database_url)
        await asyncio.to_thread(command.downgrade, config, "0003")
        await asyncio.to_thread(command.upgrade, config, "head")
        async with engine.begin() as conn:
            await conn.execute(text("CREATE TABLE moveeasy.tmp_future (id int)"))  # tabla futura
        for role in ("anon", "authenticated"):
            for table in ("users", "tmp_future"):
                allowed = await _scalar(
                    engine, f"SELECT has_table_privilege('{role}', 'moveeasy.{table}', 'SELECT')"
                )
                assert allowed is False, (role, table)
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DROP TABLE IF EXISTS moveeasy.tmp_future"))
            await conn.execute(text("REVOKE ALL ON SCHEMA moveeasy FROM anon, authenticated"))
            await conn.execute(
                text(
                    "ALTER DEFAULT PRIVILEGES IN SCHEMA moveeasy "
                    "GRANT ALL ON TABLES TO CURRENT_USER"
                )
            )
