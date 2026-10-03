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


# --- Migración 0002 (spec 03b §5): columna nula y tabla nueva, compatible con la revisión 0001 ---


@pytest.mark.anyio
async def test_0002_adds_nullable_override_column_so_0001_code_keeps_working(engine):
    """Spec 03b §5 (expand/contract): el código de la revisión anterior inserta usuarios sin
    conocer la columna nueva; queda a NULL = usa el valor por defecto (RN-1)."""
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO moveeasy.users (id, email, password_hash, is_active, created_at, "
                "updated_at) VALUES (gen_random_uuid(), 'old@example.com', 'x', true, now(), now())"
            )
        )
        override = (
            await conn.execute(
                text(
                    "SELECT analysis_quota_override FROM moveeasy.users "
                    "WHERE email = 'old@example.com'"
                )
            )
        ).scalar_one()
    assert override is None


@pytest.mark.anyio
async def test_0002_override_column_rejects_negative_values(engine):
    async with engine.connect() as conn:
        with pytest.raises(Exception, match="analysis_quota_override_non_negative"):
            await conn.execute(
                text(
                    "INSERT INTO moveeasy.users (id, email, password_hash, is_active, created_at, "
                    "updated_at, analysis_quota_override) VALUES (gen_random_uuid(), "
                    "'neg@example.com', 'x', true, now(), now(), -1)"
                )
            )


@pytest.mark.anyio
async def test_0002_global_counters_table_has_rls_and_no_policies(engine):
    async with engine.connect() as conn:
        rls = (
            await conn.execute(
                text(
                    "SELECT c.relrowsecurity FROM pg_class c JOIN pg_namespace n "
                    "ON n.oid = c.relnamespace WHERE n.nspname = 'moveeasy' "
                    "AND c.relname = 'global_usage_counters'"
                )
            )
        ).scalar_one()
        policies = (
            await conn.execute(text("SELECT count(*) FROM pg_policies WHERE schemaname='moveeasy'"))
        ).scalar_one()
        pk = (
            await conn.execute(
                text(
                    "SELECT array_agg(a.attname ORDER BY a.attname) FROM pg_index i "
                    "JOIN pg_attribute a ON a.attrelid = i.indrelid "
                    "AND a.attnum = ANY(i.indkey) "
                    "WHERE i.indrelid = 'moveeasy.global_usage_counters'::regclass "
                    "AND i.indisprimary"
                )
            )
        ).scalar_one()
    assert rls is True
    assert policies == 0
    assert pk == ["kind", "usage_date"]
