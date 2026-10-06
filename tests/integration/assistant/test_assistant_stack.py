"""Asistente de punta a punta con Postgres real (spec 07a AC-01/07/10/12/13/16, RN-18, RN-22)."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from moveeasy.application.assistant.ingest import IngestKnowledge
from moveeasy.application.assistant.llm import LLMChunk, LLMClient
from moveeasy.application.quota import ASSISTANT_KIND
from moveeasy.infrastructure.fake_embeddings import HashingEmbeddingClient
from moveeasy.infrastructure.fake_llm import FAKE_ANSWER
from moveeasy.infrastructure.knowledge_files import FileKnowledgeSource
from moveeasy.infrastructure.persistence.knowledge_store import PgVectorKnowledgeStore
from tests.integration.auth import conftest as auth_conftest

from .conftest import CHAT, Person

pytestmark = pytest.mark.anyio
KNOWLEDGE_DIR = Path(__file__).resolve().parents[3] / "data" / "knowledge"


def events(response: httpx.Response) -> list[tuple[str, dict]]:
    out = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n")
        out.append((name[7:], json.loads(data[6:])))
    return out


async def test_a_logged_in_user_gets_a_streamed_answer_and_the_quota_is_counted(alice, sql):
    response = await alice.chat()
    assert response.status_code == 200 and response.headers["content-type"].startswith(
        "text/event-stream"
    )
    got = events(response)
    assert "".join(d["text"] for n, d in got if n == "token") == FAKE_ANSWER
    assert got[-1][0] == "done"
    rows = await sql("SELECT kind, count FROM moveeasy.usage_counters")
    assert [(r[0], r[1]) for r in rows] == [(ASSISTANT_KIND, 1)]
    assert [r[0] for r in await sql("SELECT count FROM moveeasy.global_usage_counters")] == [1]


async def test_chat_without_a_token_is_401_and_nothing_is_counted(client, sql):
    response = await client.post(CHAT, json={"messages": [], "screen_context": {"route": "/"}})
    assert response.status_code == 401
    assert await sql("SELECT 1 FROM moveeasy.usage_counters") == []


async def test_the_daily_quota_is_per_user_and_independent_from_analysis(make_env, sql):
    env = make_env(assistant_daily_message_quota=1)
    async with env.client() as c1, env.client() as c2:
        alice = Person(c1, await auth_conftest.register_and_login(c1, "a@example.com"))
        bob = Person(c2, await auth_conftest.register_and_login(c2, "b@example.com"))
        assert (await alice.chat()).status_code == 200
        blocked = await alice.chat()
        assert blocked.status_code == 429 and blocked.json()["error"]["code"] == "QUOTA_EXCEEDED"
        assert (await bob.chat()).status_code == 200  # la cuota de Alice no afecta a Bob
    kinds = {r[0] for r in await sql("SELECT kind FROM moveeasy.usage_counters")}
    assert kinds == {ASSISTANT_KIND}


async def test_the_zero_override_set_in_the_database_disables_only_that_user(env, alice, bob, sql):
    await sql(
        "UPDATE moveeasy.users SET assistant_quota_override = 0 WHERE email = 'alice@example.com'"
    )
    assert (await alice.chat()).status_code == 403
    assert (await alice.chat()).json()["error"]["code"] == "ASSISTANT_NOT_ENABLED"
    assert (await bob.chat()).status_code == 200
    mine = "(SELECT id FROM moveeasy.users WHERE email = 'alice@example.com')"
    assert await sql(f"SELECT 1 FROM moveeasy.usage_counters WHERE user_id = {mine}") == []  # noqa: S608


async def test_feedback_stores_only_metadata_and_rating_again_replaces_it(alice, bob, sql):
    message_id = events(await alice.chat())[-1][1]["message_id"]
    assert (await alice.rate(message_id, "up")).status_code == 204
    assert (await alice.rate(message_id, "down")).status_code == 204  # valorar de nuevo sustituye
    assert (await bob.rate(message_id, "up")).status_code == 204  # otro usuario, otra fila
    columns = [
        r[0]
        for r in await sql(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema='moveeasy' AND table_name='assistant_feedback'"
        )
    ]
    assert not {"content", "text", "message", "comment"} & set(columns)
    rows = await sql("SELECT rating FROM moveeasy.assistant_feedback ORDER BY rating")
    assert [r[0] for r in rows] == ["down", "up"]


async def test_rn22_no_database_connection_is_held_while_the_llm_is_slow(monkeypatch, make_env):
    """Mientras el modelo tarda, el pool de la app no tiene ninguna conexión en uso."""
    from moveeasy.interfaces.api import composition

    engines = []
    real_create = composition.create_engine

    def spy(*args, **kwargs):
        engines.append(real_create(*args, **kwargs))
        return engines[-1]

    monkeypatch.setattr(composition, "create_engine", spy)
    env = make_env()
    gate, entered = asyncio.Event(), asyncio.Event()

    class SlowLLM(LLMClient):
        async def stream(self, request):
            entered.set()
            await gate.wait()
            yield LLMChunk("listo")

    env.app.state.assistant_factory._llm = SlowLLM()  # noqa: SLF001
    async with env.client() as c:
        person = Person(c, await auth_conftest.register_and_login(c, "slow@example.com"))
        task = asyncio.create_task(person.chat())
        await asyncio.wait_for(entered.wait(), 10)
        pool = engines[0].pool
        assert pool.checkedout() == 0  # el modelo está generando y no hay conexión retenida
        gate.set()
        assert (await task).status_code == 200


async def test_the_real_knowledge_index_feeds_the_answer_with_citations(make_env, session_factory):
    """Ingesta real (embedder fake, determinista) y recuperación desde pgvector hasta la cita."""
    store = PgVectorKnowledgeStore(session_factory)
    report = await IngestKnowledge(
        FileKnowledgeSource(KNOWLEDGE_DIR), HashingEmbeddingClient(768), store
    ).execute()
    assert report.added + report.unchanged >= 18
    env = make_env(assistant_min_similarity=0.05)
    async with env.client() as c:
        person = Person(c, await auth_conftest.register_and_login(c, "rag@example.com"))
        response = await person.chat("¿Cómo empaqueto la vajilla y los platos?", field_id=None)
    got = events(response)
    citations = [d for n, d in got if n == "citation"]
    assert citations and all(set(d) == {"document_id", "title", "source_ref"} for d in citations)
    assert got[-1][0] == "done" and [n for n, _ in got].index("citation") > 0
