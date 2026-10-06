"""CLI de ingesta (spec 07a D10, AC-11, AC-21) con Postgres real y el embedder fake de dev."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.anyio
ROOT = Path(__file__).resolve().parents[3]
MODULE = "moveeasy.interfaces.cli.ingest_knowledge"
POOLER = (
    "postgresql://postgres.abcdefgh:S3cret-pw@aws-0-eu-west-1.pooler.supabase.com:5432/postgres"
)


def run(url: str, *args: str, **env_extra: str) -> subprocess.CompletedProcess:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(ROOT / "src"),
        "DATABASE_URL": url,
        **env_extra,
    }
    return subprocess.run(  # noqa: S603 - comando fijo del propio proyecto
        [sys.executable, "-m", MODULE, *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        check=False,
        cwd=ROOT,
    )


@pytest.fixture
async def clean(engine):
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE moveeasy.knowledge_documents CASCADE"))
    return engine


async def counts(engine):
    async with engine.connect() as conn:
        docs = (
            await conn.execute(text("SELECT count(*) FROM moveeasy.knowledge_documents"))
        ).scalar_one()
        chunks = (
            await conn.execute(text("SELECT count(*) FROM moveeasy.knowledge_chunks"))
        ).scalar_one()
        models = (
            await conn.execute(
                text(
                    "SELECT DISTINCT embedding_model, embedding_dim FROM moveeasy.knowledge_chunks"
                )
            )
        ).all()
    return docs, chunks, models


async def test_the_first_run_ingests_every_document_with_the_fake_embedder(database_url, clean):
    result = run(database_url)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "embeddings: FAKE (no semántico), modelo=fake-hash-768, dimensión=768" in result.stdout
    assert "añadidos=18 actualizados=0 sin_cambios=0" in result.stdout
    docs, chunks, models = await counts(clean)
    assert docs == 18 and chunks >= 40 and models == [("fake-hash-768", 768)]


async def test_a_second_run_does_not_re_embed_anything(database_url, clean):
    """AC-11."""
    run(database_url)
    result = run(database_url)
    assert result.returncode == 0
    assert "añadidos=0 actualizados=0 sin_cambios=18" in result.stdout
    assert "llamadas_embedding=0" in result.stdout


async def test_stale_documents_are_reported_and_only_removed_with_prune(database_url, clean):
    run(database_url)
    async with clean.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO moveeasy.knowledge_documents (document_id, title, source_ref, "
                "license, language, content_hash, embedding_model, embedding_dim, chunk_count, "
                "updated_at) VALUES ('viejo-borrado', 'Viejo', 'x', 'p', 'es', 'h', "
                "'fake-hash-768', 768, 0, now())"
            )
        )
    kept = run(database_url)
    assert "huérfanos=1" in kept.stdout and "--prune" in kept.stdout
    assert (await counts(clean))[0] == 19
    pruned = run(database_url, "--prune")
    assert "eliminados=1" in pruned.stdout and (await counts(clean))[0] == 18


def test_it_refuses_the_fake_embedder_for_a_real_target_before_connecting():
    """AC-21: ni siquiera intenta conectar (el host ni existe)."""
    result = run(POOLER + "?sslmode=require", "--require-real-embedder")
    assert result.returncode == 1 and "el embedder activo es el FAKE" in result.stderr
    assert "S3cret-pw" not in result.stdout + result.stderr and "Traceback" not in result.stderr


def test_show_target_masks_the_host_and_the_project_and_never_prints_secrets():
    result = run(
        POOLER + "?sslmode=require",
        "--require-real-embedder",
        "--show-target",
        APP_ENV="pro",
        GEMINI_API_KEY="AIza-fake-key-for-tests",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (
        "destino: host=aws***.pooler.supabase.com port=5432 db=postgres user=postgres.***"
        in result.stdout
    )
    assert "embeddings: real, modelo=gemini-embedding-001, dimensión=768" in result.stdout
    output = result.stdout + result.stderr
    assert "S3cret-pw" not in output and "abcdefgh" not in output and "AIza-fake" not in output


def test_pro_without_the_gemini_key_fails_naming_it_and_nothing_else():
    result = run(POOLER + "?sslmode=require", APP_ENV="pro")
    assert result.returncode == 1 and "GEMINI_API_KEY" in result.stderr
    assert "S3cret-pw" not in result.stdout + result.stderr


def test_an_unreachable_database_gives_one_classified_line_without_secrets():
    result = run("postgresql://u:S3cret-pw@127.0.0.1:1/x")
    assert result.returncode == 1 and "Traceback" not in result.stderr
    assert "S3cret-pw" not in result.stdout + result.stderr
    assert len(result.stderr.strip().splitlines()) == 1
