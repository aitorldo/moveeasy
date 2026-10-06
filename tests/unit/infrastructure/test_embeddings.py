"""Embeddings (spec 07a D3, §12.2): task_type, 768 dimensiones, normalización L2 y errores."""

import math
from types import SimpleNamespace

import httpx
import pytest
from google.genai import errors

from moveeasy.application.assistant.errors import AssistantUnavailableError, UnavailableReason
from moveeasy.infrastructure.fake_embeddings import FAKE_MODEL, HashingEmbeddingClient
from moveeasy.infrastructure.gemini_embeddings import (
    TASK_DOCUMENT,
    TASK_QUERY,
    GeminiEmbeddingClient,
    l2_normalize,
)

pytestmark = pytest.mark.anyio
DIM = 768


@pytest.fixture
def anyio_backend():
    return "asyncio"


class FakeModels:
    """`client.aio.models` falso: registra las llamadas y responde con vectores o errores."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls: list[dict] = []

    async def embed_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": list(contents), "config": config})
        outcome = self.outcomes.pop(0) if self.outcomes else None
        if isinstance(outcome, Exception):
            raise outcome
        if outcome is not None:
            return outcome
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=[3.0] + [4.0] + [0.0] * (DIM - 2)) for _ in contents]
        )


def gemini(*outcomes, **kw):
    models = FakeModels(*outcomes)
    client = SimpleNamespace(aio=SimpleNamespace(models=models))
    sleeps: list[float] = []

    async def sleep(seconds):
        sleeps.append(seconds)

    return (
        GeminiEmbeddingClient(client, "gemini-embedding-001", DIM, sleep=sleep, **kw),
        models,
        sleeps,
    )


def api_error(code):
    return errors.APIError(code, {"error": {"message": "SECRETO del proveedor", "status": "X"}})


async def test_documents_use_retrieval_document_and_768_dimensions():
    embedder, models, _ = gemini()
    vectors = await embedder.embed_documents(["uno", "dos"])
    (call,) = models.calls
    assert call["model"] == "gemini-embedding-001" and call["contents"] == ["uno", "dos"]
    assert call["config"].task_type == TASK_DOCUMENT == "RETRIEVAL_DOCUMENT"
    assert call["config"].output_dimensionality == 768
    assert len(vectors) == 2 and all(len(v) == DIM for v in vectors)


async def test_queries_use_retrieval_query():
    embedder, models, _ = gemini()
    vector = await embedder.embed_query("¿cómo empaqueto la vajilla?")
    assert models.calls[0]["config"].task_type == TASK_QUERY == "RETRIEVAL_QUERY"
    assert models.calls[0]["contents"] == ["¿cómo empaqueto la vajilla?"] and len(vector) == DIM


async def test_vectors_are_l2_normalized_because_the_dimension_is_not_3072():
    embedder, _, _ = gemini()
    (vector,) = await embedder.embed_documents(["x"])
    assert math.sqrt(sum(v * v for v in vector)) == pytest.approx(1.0)
    assert vector[0] == pytest.approx(0.6) and vector[1] == pytest.approx(0.8)  # 3-4-5


async def test_large_inputs_are_split_in_batches():
    embedder, models, _ = gemini(batch_size=2)
    vectors = await embedder.embed_documents(["a", "b", "c", "d", "e"])
    assert [len(c["contents"]) for c in models.calls] == [2, 2, 1] and len(vectors) == 5


async def test_an_empty_list_makes_no_call_and_an_empty_query_is_rejected():
    embedder, models, _ = gemini()
    assert await embedder.embed_documents([]) == [] and models.calls == []
    with pytest.raises(ValueError):
        await embedder.embed_query("   ")


async def test_the_free_tier_limit_is_translated_after_retrying_without_the_provider_message():
    embedder, models, sleeps = gemini(api_error(429), api_error(429), api_error(429))
    with pytest.raises(AssistantUnavailableError) as error:
        await embedder.embed_query("hola")
    assert error.value.reason is UnavailableReason.PROVIDER_LIMIT
    assert len(models.calls) == 3 and sleeps == [2.0, 4.0]
    assert "SECRETO" not in str(error.value) and error.value.__cause__ is None


async def test_a_transient_error_is_retried_and_then_succeeds():
    embedder, models, _ = gemini(api_error(503))
    assert len(await embedder.embed_query("hola")) == DIM and len(models.calls) == 2


@pytest.mark.parametrize("code", [400, 401, 403, 404])
async def test_client_errors_are_not_retried_and_become_provider_down(code):
    embedder, models, _ = gemini(api_error(code))
    with pytest.raises(AssistantUnavailableError) as error:
        await embedder.embed_query("hola")
    assert error.value.reason is UnavailableReason.PROVIDER_DOWN and len(models.calls) == 1


async def test_network_failures_and_timeouts_are_translated():
    embedder, _, _ = gemini(
        httpx.ConnectError("boom"), httpx.ConnectError("boom"), httpx.ConnectError("boom")
    )
    with pytest.raises(AssistantUnavailableError) as net:
        await embedder.embed_query("hola")
    assert net.value.reason is UnavailableReason.PROVIDER_DOWN
    timeout, _, _ = gemini(TimeoutError(), attempts=1)
    with pytest.raises(AssistantUnavailableError) as slow:
        await timeout.embed_query("hola")
    assert slow.value.reason is UnavailableReason.TIMEOUT and not slow.value.refundable


async def test_a_response_with_the_wrong_shape_is_rejected():
    wrong = SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1] * 10)])
    embedder, _, _ = gemini(wrong)
    with pytest.raises(AssistantUnavailableError):
        await embedder.embed_query("hola")


def test_l2_normalize_leaves_a_zero_vector_alone():
    assert l2_normalize([0.0, 0.0]) == [0.0, 0.0]


# --- Embedder fake de dev ------------------------------------------------------------------


async def test_the_fake_is_deterministic_normalized_and_declared_fake():
    fake = HashingEmbeddingClient()
    first = await fake.embed_documents(["Envuelve la vajilla con papel"])
    again = await HashingEmbeddingClient().embed_documents(["Envuelve la vajilla con papel"])
    assert first == again  # también entre instancias y procesos (sha256, no `hash()`)
    assert len(first[0]) == 768 and math.sqrt(sum(v * v for v in first[0])) == pytest.approx(1.0)
    assert fake.is_fake is True and fake.model == FAKE_MODEL and fake.dimension == 768


async def test_the_fake_shares_vocabulary_but_is_not_semantic():
    fake = HashingEmbeddingClient()
    doc = (await fake.embed_documents(["envuelve cada plato de la vajilla con papel de embalar"]))[
        0
    ]
    same_words = await fake.embed_query("papel de embalar para la vajilla")
    other = await fake.embed_query("agujeros negros y astronomía")
    cos = lambda a, b: sum(x * y for x, y in zip(a, b, strict=True))  # noqa: E731
    assert cos(doc, same_words) > cos(doc, other)
    # sin vocabulario común no hay parecido, aunque el significado sea el mismo (no es semántico)
    synonym = await fake.embed_query("enrolla los platos con papel de periódico")
    assert cos(doc, synonym) < cos(doc, same_words)


async def test_the_fake_handles_text_without_words():
    (vector,) = await HashingEmbeddingClient().embed_documents(["!!! ???"])
    assert vector[0] == 1.0 and sum(v * v for v in vector) == 1.0
