"""Spec 05a RN-9, CA-6, CA-7: `db-check` (solo lectura) y `migrate --check`."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text

from moveeasy.infrastructure.persistence.check import head_revision

pytestmark = pytest.mark.anyio

ROOT = Path(__file__).resolve().parents[3]


def run_module(module: str, url: str, *args: str) -> subprocess.CompletedProcess:
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(ROOT / "src"), "DATABASE_URL": url}
    return subprocess.run(  # noqa: S603 - comando fijo del propio proyecto
        [sys.executable, "-m", module, *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=False,
    )


def db_check(url: str) -> subprocess.CompletedProcess:
    return run_module("moveeasy.infrastructure.persistence.check", url)


async def test_db_check_reports_a_healthy_database_and_never_prints_the_password(database_url):
    result = db_check(database_url)
    assert result.returncode == 0, result.stdout + result.stderr
    out = result.stdout
    assert "conexión: OK (PostgreSQL" in out
    assert "extensión vector: instalada" in out and "esquema extensions" in out
    assert "en la última revisión" in out
    assert "tablas sin RLS en moveeasy: ninguna" in out
    assert "no aplica (no hay rol authenticator)" in out
    password = database_url.split(":")[2].split("@")[0]
    assert password not in out + result.stderr


async def test_db_check_reports_tables_without_rls_in_public_without_touching_them(
    engine, database_url
):
    """RN-9: en `public` solo se informa (y no se modifica)."""
    async with engine.begin() as conn:
        await conn.execute(text("CREATE TABLE public.ajena_sin_rls (id int)"))
    try:
        result = db_check(database_url)
        assert result.returncode == 0
        assert "tablas sin RLS en public (solo informativo): ajena_sin_rls" in result.stdout
        async with engine.connect() as conn:
            rls = (
                await conn.execute(
                    text("SELECT relrowsecurity FROM pg_class WHERE relname = 'ajena_sin_rls'")
                )
            ).scalar_one()
        assert rls is False
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DROP TABLE public.ajena_sin_rls"))


async def test_db_check_fails_when_a_moveeasy_table_has_no_rls(engine, database_url):
    """CA-5, CA-6: una tabla de `moveeasy` sin RLS hace fallar la comprobación."""
    async with engine.begin() as conn:
        await conn.execute(text("CREATE TABLE moveeasy.futura_sin_rls (id int)"))
    try:
        result = db_check(database_url)
        assert result.returncode == 1
        assert "PROBLEMA: tablas sin RLS en moveeasy: futura_sin_rls" in result.stdout
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DROP TABLE moveeasy.futura_sin_rls"))


async def test_db_check_flags_moveeasy_exposed_in_postgrest_schemas(engine, database_url):
    """RN-9: si `moveeasy` está en pgrst.db_schemas del rol authenticator, falla."""
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticator') "
                "THEN CREATE ROLE authenticator NOLOGIN; END IF; END $$"
            )
        )
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text("ALTER ROLE authenticator SET pgrst.db_schemas = 'public,graphql_public'")
            )
        ok = db_check(database_url)
        assert ok.returncode == 0 and "moveeasy NO está en Exposed schemas" in ok.stdout
        async with engine.begin() as conn:
            await conn.execute(
                text("ALTER ROLE authenticator SET pgrst.db_schemas = 'public,moveeasy'")
            )
        bad = db_check(database_url)
        assert bad.returncode == 1 and "ESTÁ en Exposed schemas" in bad.stdout
        async with engine.begin() as conn:
            await conn.execute(text("ALTER ROLE authenticator RESET pgrst.db_schemas"))
        unknown = db_check(database_url)
        assert unknown.returncode == 0 and "no se puede leer pgrst.db_schemas" in unknown.stdout
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DROP ROLE IF EXISTS authenticator"))


def test_db_check_failure_prints_one_classified_line_without_secrets():
    secret = "Sup3r-S3cret-pw"
    result = db_check(
        f"postgresql://postgres.abc:{secret}@nohost.invalid:5432/postgres?sslmode=require"
    )
    assert result.returncode == 1
    assert "db_check_failed reason=DNS" in result.stderr
    assert "Traceback" not in result.stderr and secret not in result.stdout + result.stderr
    assert "nohost.invalid" not in result.stderr


async def test_migrate_check_exit_codes(database_url):
    """`migrate --check`: 0 en la última revisión, 2 si hay migraciones pendientes."""
    ok = run_module("moveeasy.infrastructure.persistence.migrate", database_url, "--check")
    assert ok.returncode == 0 and f"migrations_ok revision={head_revision()}" in ok.stdout
    # Una BD sin migrar (base vacía creada al vuelo) está «pendiente»
    from sqlalchemy.engine import make_url

    admin = make_url(database_url).set(database="postgres")
    empty = make_url(database_url).set(database="moveeasy_empty_check")
    import asyncpg

    conn = await asyncpg.connect(admin.render_as_string(hide_password=False))
    try:
        await conn.execute("DROP DATABASE IF EXISTS moveeasy_empty_check")
        await conn.execute("CREATE DATABASE moveeasy_empty_check")
    finally:
        await conn.close()
    try:
        pending = run_module(
            "moveeasy.infrastructure.persistence.migrate",
            empty.render_as_string(hide_password=False),
            "--check",
        )
        assert pending.returncode == 2
        assert "migrations_pending current=sin migrar" in pending.stderr
        assert "make migrate-supabase CONFIRM=yes" in pending.stderr
    finally:
        conn = await asyncpg.connect(admin.render_as_string(hide_password=False))
        try:
            await conn.execute("DROP DATABASE IF EXISTS moveeasy_empty_check")
        finally:
            await conn.close()


async def test_db_check_reads_the_per_database_setting_of_authenticator(engine, database_url):
    """El ajuste puede estar por base de datos (ALTER ROLE ... IN DATABASE ... SET)."""
    dbname = database_url.rsplit("/", 1)[1].split("?")[0]
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='authenticator') "
                "THEN CREATE ROLE authenticator NOLOGIN; END IF; END $$"
            )
        )
        await conn.execute(
            text(
                f'ALTER ROLE authenticator IN DATABASE "{dbname}" '  # noqa: S608
                "SET pgrst.db_schemas = 'public,moveeasy'"
            )
        )
    try:
        bad = db_check(database_url)
        assert bad.returncode == 1 and "ESTÁ en Exposed schemas" in bad.stdout
    finally:
        async with engine.begin() as conn:
            await conn.execute(text(f'ALTER ROLE authenticator IN DATABASE "{dbname}" RESET ALL'))
            await conn.execute(text("DROP ROLE IF EXISTS authenticator"))


async def test_db_check_reports_the_assistant_knowledge(engine, database_url):
    """Spec 07a 6b: tras ingerir, `db-check` muestra documentos, chunks y modelo/dimensión."""
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE moveeasy.knowledge_documents CASCADE"))
    empty = db_check(database_url)
    assert (
        "conocimiento del asistente: 0 documentos, 0 chunks, embeddings sin chunks" in empty.stdout
    )
    ingest = subprocess.run(  # noqa: S603 - comando fijo del propio proyecto
        [sys.executable, "-m", "moveeasy.interfaces.cli.ingest_knowledge"],
        capture_output=True,
        text=True,
        env={
            "PATH": os.environ.get("PATH", ""),
            "PYTHONPATH": str(ROOT / "src"),
            "DATABASE_URL": database_url,
        },
        timeout=120,
        check=False,
    )
    assert ingest.returncode == 0, ingest.stderr
    full = db_check(database_url)
    assert "conocimiento del asistente: 18 documentos" in full.stdout
    assert "embeddings fake-hash-768/768" in full.stdout and full.returncode == 0
