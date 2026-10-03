"""Migración 0001 (spec 03 §7, RN-15): esquema propio, tablas y RLS."""

import pytest
from sqlalchemy import text

from moveeasy.infrastructure.persistence.migrate import upgrade_to_head


@pytest.mark.anyio
async def test_tables_live_in_own_schema_with_rls_and_no_policies(engine):
    async with engine.connect() as conn:
        tables = (
            await conn.execute(
                text(
                    "SELECT c.relname, c.relrowsecurity FROM pg_class c "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'moveeasy' AND c.relkind = 'r' ORDER BY 1"
                )
            )
        ).all()
        policies = (
            await conn.execute(text("SELECT count(*) FROM pg_policies WHERE schemaname='moveeasy'"))
        ).scalar_one()
        public_tables = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename IN "
                    "('users','refresh_tokens','usage_counters')"
                )
            )
        ).scalar_one()
    by_name = dict(tables)
    assert {"users", "refresh_tokens", "usage_counters"} <= set(by_name)
    assert all(by_name[t] for t in ("users", "refresh_tokens", "usage_counters"))  # RLS activo
    assert policies == 0
    assert public_tables == 0


def test_upgrade_is_idempotent(database_url):
    upgrade_to_head(database_url)  # ya aplicada por la fixture: no debe fallar
