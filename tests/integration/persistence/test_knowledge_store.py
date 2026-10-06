"""PgVectorKnowledgeStore y SqlFeedbackRepository con Postgres real y pgvector (spec 07a §8, §12.3).

Cubre: upsert, búsqueda por similitud, reemplazo atómico, verificación de modelo/dimensión,
RN-22 (el pool queda libre tras cada operación) y los datos de feedback (D8).
"""

import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import AsyncAdaptedQueuePool

from moveeasy.application.assistant.errors import KnowledgeIndexMismatchError
from moveeasy.application.assistant.ports import EmbeddedChunk
from moveeasy.application.errors import StorageUnavailableError
from moveeasy.domain.assistant import AssistantFeedback, FeedbackRating
from moveeasy.domain.knowledge import KnowledgeDocument
from moveeasy.infrastructure.persistence.engine import to_async_url
from moveeasy.infrastructure.persistence.knowledge_store import (
    PgVectorKnowledgeStore,
    SqlFeedbackRepository,
    vector_literal,
)
from moveeasy.infrastructure.persistence.repositories import SqlUserRepository

pytestmark = pytest.mark.anyio
DIM, MODEL = 768, "gemini-embedding-001"


def unit(index: int, other: int | None = None, weight: float = 0.0) -> tuple[float, ...]:
    vector = [0.0] * DIM
    vector[index] = 1.0
    if other is not None:
        vector[other] = weight
    return tuple(vector)


def document(doc_id="doc-a", title="Vajilla", body="Envuelve cada plato por separado con papel."):
    return KnowledgeDocument(doc_id, title, f"data/{doc_id}.md", "propia", "es", ("t",), body * 2)


def chunks(*vectors):
    return [EmbeddedChunk(i, f"Sec {i}", f"texto {i}", v) for i, v in enumerate(vectors)]


@pytest.fixture
async def store(session_factory, engine):
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE moveeasy.knowledge_documents CASCADE"))
    return PgVectorKnowledgeStore(session_factory)


async def search(store, vector, *, k=5, min_score=0.0, model=MODEL, dim=DIM):
    return await store.search(vector, k, min_score, model, dim)


# --- upsert y búsqueda ------------------------------------------------------------------------


async def test_search_returns_chunks_by_cosine_similarity_with_their_metadata(store):
    await store.replace_document(
        document("doc-a", "Vajilla"), chunks(unit(0), unit(1, 0, 0.5)), MODEL, DIM
    )
    await store.replace_document(document("doc-b", "Libros"), chunks(unit(2)), MODEL, DIM)
    found = await search(store, unit(0))
    assert [c.chunk_id for c in found][:2] == ["doc-a:0", "doc-a:1"]
    assert found[0].score == pytest.approx(1.0, abs=1e-6)
    assert 0.0 < found[1].score < 1.0
    assert (found[0].title, found[0].source_ref, found[0].section) == (
        "Vajilla",
        "data/doc-a.md",
        "Sec 0",
    )
    assert found[0].text == "texto 0"


async def test_top_k_and_the_minimum_score_are_applied(store):
    await store.replace_document(document(), chunks(unit(0), unit(1, 0, 0.5), unit(2)), MODEL, DIM)
    assert len(await search(store, unit(0), k=1)) == 1
    # coseno de (e1 + 0,5·e0) con e0 = 0,447: entra con 0,4 y queda fuera con 0,5
    assert [c.chunk_id for c in await search(store, unit(0), min_score=0.4)] == [
        "doc-a:0",
        "doc-a:1",
    ]
    assert [c.chunk_id for c in await search(store, unit(0), min_score=0.5)] == ["doc-a:0"]
    assert await search(store, unit(5), min_score=0.99) == []


async def test_replacing_a_document_swaps_its_chunks_instead_of_duplicating(store):
    await store.replace_document(document(), chunks(unit(0), unit(1)), MODEL, DIM)
    await store.replace_document(
        document(body="Texto nuevo del documento de la vajilla."), chunks(unit(3)), MODEL, DIM
    )
    stored = await store.list_documents()
    assert stored["doc-a"].chunk_count == 1 and len(stored) == 1
    assert [c.chunk_id for c in await search(store, unit(3))] == ["doc-a:0"]


async def test_the_listing_exposes_hash_model_and_dimension_for_idempotent_ingestion(store):
    doc = document()
    await store.replace_document(doc, chunks(unit(0)), MODEL, DIM)
    stored = (await store.list_documents())["doc-a"]
    assert (stored.content_hash, stored.embedding_model, stored.embedding_dim) == (
        doc.content_hash,
        MODEL,
        DIM,
    )


async def test_delete_removes_the_document_and_its_chunks(store):
    await store.replace_document(document(), chunks(unit(0)), MODEL, DIM)
    assert await store.delete_document("doc-a") is True
    assert await store.delete_document("doc-a") is False
    assert await search(store, unit(0)) == []


async def test_hostile_text_is_stored_literally_never_executed(store):
    evil = "'); DROP TABLE moveeasy.users; -- <img src=x onerror=alert(1)>"
    await store.replace_document(document(title=evil), chunks(unit(0)), MODEL, DIM)
    assert (await search(store, unit(0)))[0].title == evil


# --- Atomicidad (spec 8: «sin cambios parciales») ---------------------------------------------


async def test_a_failing_replace_leaves_the_previous_version_intact(store):
    await store.replace_document(document(), chunks(unit(0), unit(1)), MODEL, DIM)
    broken = [
        EmbeddedChunk(0, "ok", "texto", unit(2)),
        EmbeddedChunk(1, "mal", "texto", (0.1,) * 10),
    ]
    with pytest.raises(StorageUnavailableError):
        await store.replace_document(
            document(body="Nueva versión rota del documento de prueba."), broken, MODEL, DIM
        )
    assert (await store.list_documents())["doc-a"].chunk_count == 2
    assert [c.chunk_id for c in await search(store, unit(1))][:1] == ["doc-a:1"]


# --- Modelo y dimensión (D-A10) ---------------------------------------------------------------


async def test_search_is_rejected_when_the_stored_model_differs_from_the_configured_one(store):
    await store.replace_document(document(), chunks(unit(0)), "otro-modelo", DIM)
    with pytest.raises(KnowledgeIndexMismatchError):
        await search(store, unit(0))


async def test_search_is_rejected_when_the_configured_dimension_differs_from_the_column(store):
    with pytest.raises(KnowledgeIndexMismatchError):
        await store.search((0.1,) * 512, 5, 0.0, MODEL, 512)
    with pytest.raises(
        KnowledgeIndexMismatchError
    ):  # y consulta con otra longitud que la configurada
        await store.search(unit(0)[:100], 5, 0.0, MODEL, DIM)


async def test_an_empty_store_is_not_a_mismatch_it_just_has_nothing(store):
    assert await search(store, unit(0)) == []
    await store.verify(MODEL, DIM)  # no lanza


async def test_verification_is_cached_between_searches_and_reset_by_writes(store, monkeypatch):
    await store.replace_document(document(), chunks(unit(0)), MODEL, DIM)
    calls = []
    real = store.verify

    async def counting(model, dim):
        calls.append(1)
        await real(model, dim)

    monkeypatch.setattr(store, "verify", counting)
    await search(store, unit(0))
    await search(store, unit(0))
    assert len(calls) == 1  # una sola comprobación para dos búsquedas
    await store.delete_document("doc-a")
    await search(store, unit(0))
    assert len(calls) == 2  # un cambio del contenido la invalida


# --- RN-22: conexiones cortas -----------------------------------------------------------------


async def test_every_operation_returns_its_connection_to_the_pool(database_url, store):
    engine = create_async_engine(
        to_async_url(database_url), poolclass=AsyncAdaptedQueuePool, pool_size=2, max_overflow=0
    )
    try:
        pooled = PgVectorKnowledgeStore(async_sessionmaker(engine, expire_on_commit=False))
        await pooled.replace_document(document(), chunks(unit(0)), MODEL, DIM)
        await search(pooled, unit(0))
        await pooled.list_documents()
        assert engine.pool.checkedout() == 0  # nada retenido tras las operaciones
        # y 20 búsquedas simultáneas con un pool de 2 no se bloquean entre sí
        results = await asyncio.wait_for(
            asyncio.gather(*(search(pooled, unit(0)) for _ in range(20))), timeout=30
        )
        assert all(r[0].chunk_id == "doc-a:0" for r in results) and engine.pool.checkedout() == 0
    finally:
        await engine.dispose()


def test_the_vector_literal_is_the_text_form_pgvector_expects():
    assert vector_literal([0.1, 0.25, 1.0]) == "[0.1,0.25,1]"
    assert vector_literal([1e-9]) == "[1e-09]"


# --- Feedback (D8) ----------------------------------------------------------------------------


@pytest.fixture
async def feedback_parts(session_factory, make_user, engine):
    repo = SqlFeedbackRepository(session_factory)
    user = make_user()
    await SqlUserRepository(session_factory).add(user)
    return repo, user, engine


def feedback(user, message_id, rating=FeedbackRating.UP, route="/moves"):
    return AssistantFeedback(user.id, message_id, rating, route, datetime(2026, 10, 6, tzinfo=UTC))


async def rows(engine, user):
    async with engine.connect() as conn:
        return (
            await conn.execute(
                text(
                    "SELECT message_id, rating, route FROM moveeasy.assistant_feedback "
                    "WHERE user_id = :u"
                ),
                {"u": user.id},
            )
        ).all()


async def test_feedback_is_saved_as_metadata_and_a_new_rating_replaces_the_previous_one(
    feedback_parts,
):
    repo, user, engine = feedback_parts
    message = uuid4()
    await repo.add(feedback(user, message, FeedbackRating.UP))
    await repo.add(feedback(user, message, FeedbackRating.DOWN, "/moves/[id]"))
    assert await rows(engine, user) == [(message, "down", "/moves/[id]")]


async def test_feedback_table_has_no_column_for_message_content(engine):
    async with engine.connect() as conn:
        columns = {
            r[0]
            for r in (
                await conn.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema='moveeasy' AND table_name='assistant_feedback'"
                    )
                )
            ).all()
        }
    assert columns == {"id", "user_id", "message_id", "rating", "route", "created_at"}


async def test_feedback_is_deleted_with_the_account(feedback_parts, session_factory):
    repo, user, engine = feedback_parts
    await repo.add(feedback(user, uuid4()))
    assert await SqlUserRepository(session_factory).delete(user.id) is True
    assert await rows(engine, user) == []


async def test_an_invalid_rating_is_rejected_by_the_database(feedback_parts):
    _, user, engine = feedback_parts
    with pytest.raises(Exception, match="assistant_feedback_rating_check"):
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO moveeasy.assistant_feedback "
                    "(user_id, message_id, rating, route, created_at) "
                    "VALUES (:u, :m, 'regular', '/moves', now())"
                ),
                {"u": user.id, "m": uuid4()},
            )


# --- RLS (D9) ---------------------------------------------------------------------------------


async def test_the_new_tables_have_rls_and_no_public_privileges(engine):
    tables = ("knowledge_documents", "knowledge_chunks", "assistant_feedback")
    async with engine.begin() as conn:
        for role in ("anon", "authenticated"):
            await conn.execute(
                text(
                    f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='{role}') "  # noqa: S608
                    f"THEN CREATE ROLE {role} NOLOGIN; END IF; END $$"
                )
            )
    async with engine.connect() as conn:
        rls = dict(
            (
                await conn.execute(
                    text(
                        "SELECT c.relname, c.relrowsecurity FROM pg_class c JOIN pg_namespace n "
                        "ON n.oid = c.relnamespace WHERE n.nspname='moveeasy' "
                        "AND c.relname = ANY(:t)"
                    ),
                    {"t": list(tables)},
                )
            ).all()
        )
        assert rls == dict.fromkeys(tables, True)
        for role in ("anon", "authenticated"):
            for table in tables:
                allowed = (
                    await conn.execute(
                        text(f"SELECT has_table_privilege('{role}', 'moveeasy.{table}', 'SELECT')")  # noqa: S608
                    )
                ).scalar_one()
                assert allowed is False, (role, table)
        policies = (
            await conn.execute(text("SELECT count(*) FROM pg_policies WHERE schemaname='moveeasy'"))
        ).scalar_one()
        assert policies == 0


async def test_verify_dimension_checks_only_the_column_so_ingestion_can_change_model(store):
    await store.replace_document(document(), chunks(unit(0)), "modelo-viejo", DIM)
    await store.verify_dimension(DIM)  # otro modelo guardado: la ingesta puede sustituirlo
    with pytest.raises(KnowledgeIndexMismatchError):
        await store.verify_dimension(512)
