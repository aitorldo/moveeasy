"""IngestKnowledge (spec 07a §8, §12.1, AC-11): idempotencia, cambios, borrados y validación."""

import pytest

from moveeasy.application.assistant.errors import (
    KnowledgeIndexMismatchError,
    KnowledgeValidationError,
)
from moveeasy.application.assistant.ingest import EmbeddingDimensionError, IngestKnowledge
from moveeasy.application.assistant.ports import KnowledgeSource
from moveeasy.domain.knowledge import KnowledgeDocument
from tests.unit.application.assistant_fakes import BagOfWordsEmbedding, InMemoryKnowledgeStore

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def doc(doc_id="vajilla", body=None, title=None):
    text = body or f"# {doc_id.title()}\n\nEnvuelve cada pieza por separado con papel de embalar."
    return KnowledgeDocument(
        doc_id, title or doc_id.title(), f"Guía: {doc_id}", "propia", "es", ("t",), text
    )


class ListSource(KnowledgeSource):
    def __init__(self, *docs, error=None):
        self.docs, self.error = list(docs), error

    def load_all(self):
        if self.error:
            raise self.error
        return list(self.docs)


def parts(*docs, embeddings=None, store=None, **kw):
    embeddings = embeddings or BagOfWordsEmbedding()
    store = store or InMemoryKnowledgeStore()
    return IngestKnowledge(ListSource(*docs), embeddings, store, **kw), embeddings, store


async def test_the_first_run_embeds_and_stores_every_document():
    use_case, emb, store = parts(doc("doc-a"), doc("doc-b"))
    report = await use_case.execute()
    assert (report.added, report.updated, report.unchanged) == (2, 0, 0)
    assert set(store.documents) == {"doc-a", "doc-b"} and report.embedding_calls == 2 == len(
        emb.document_calls
    )
    _, model, dim, chunks = store.documents["doc-a"]
    assert (model, dim) == ("fake-test", 16) and chunks[0].section == "Doc-A"


async def test_a_second_run_does_not_re_embed_unchanged_documents():
    """AC-11."""
    use_case, emb, store = parts(doc("doc-a"), doc("doc-b"))
    await use_case.execute()
    calls_before = len(emb.document_calls)
    report = await use_case.execute()
    assert (report.added, report.updated, report.unchanged, report.embedding_calls) == (0, 0, 2, 0)
    assert len(emb.document_calls) == calls_before and not report.changed
    assert store.replace_calls == ["doc-a", "doc-b"]  # nada nuevo escrito


async def test_only_the_changed_document_is_re_embedded():
    emb, store = BagOfWordsEmbedding(), InMemoryKnowledgeStore()
    await IngestKnowledge(ListSource(doc("doc-a"), doc("doc-b")), emb, store).execute()
    changed = doc(
        "doc-a", body="# A\n\nTexto completamente nuevo sobre cómo embalar la vajilla fina."
    )
    report = await IngestKnowledge(ListSource(changed, doc("doc-b")), emb, store).execute()
    assert (report.added, report.updated, report.unchanged) == (0, 1, 1)
    assert "nuevo" in store.documents["doc-a"][3][0].text


async def test_changing_the_embedding_model_or_dimension_re_embeds_everything():
    store = InMemoryKnowledgeStore()
    await IngestKnowledge(
        ListSource(doc("doc-a")), BagOfWordsEmbedding("modelo-1"), store
    ).execute()
    report = await IngestKnowledge(
        ListSource(doc("doc-a")), BagOfWordsEmbedding("modelo-2"), store
    ).execute()
    assert (report.updated, report.unchanged) == (1, 0) and store.documents["doc-a"][
        1
    ] == "modelo-2"


async def test_removed_documents_are_kept_unless_prune_is_explicit():
    emb, store = BagOfWordsEmbedding(), InMemoryKnowledgeStore()
    await IngestKnowledge(ListSource(doc("doc-a"), doc("doc-b")), emb, store).execute()
    kept = await IngestKnowledge(ListSource(doc("doc-a")), emb, store).execute()
    assert (kept.removed, kept.orphaned) == (0, 1) and "doc-b" in store.documents
    pruned = await IngestKnowledge(ListSource(doc("doc-a")), emb, store).execute(prune=True)
    assert (pruned.removed, pruned.orphaned) == (1, 0) and "doc-b" not in store.documents


async def test_invalid_documents_abort_before_any_write():
    emb, store = BagOfWordsEmbedding(), InMemoryKnowledgeStore()
    error = KnowledgeValidationError(["vajilla.md: front-matter incompleto"])
    use_case = IngestKnowledge(ListSource(doc("doc-a"), error=error), emb, store)
    with pytest.raises(KnowledgeValidationError):
        await use_case.execute()
    assert store.documents == {} and emb.document_calls == [] and store.replace_calls == []


async def test_a_failure_in_one_document_leaves_the_others_consistent_and_a_rerun_completes():
    emb, store = BagOfWordsEmbedding(), InMemoryKnowledgeStore()
    store.fail_on_replace = "doc-b"
    with pytest.raises(RuntimeError):
        await IngestKnowledge(
            ListSource(doc("doc-a"), doc("doc-b"), doc("doc-c")), emb, store
        ).execute()
    assert set(store.documents) == {"doc-a"}  # b falló, atómico; c no llegó a procesarse
    store.fail_on_replace = None
    report = await IngestKnowledge(
        ListSource(doc("doc-a"), doc("doc-b"), doc("doc-c")), emb, store
    ).execute()
    assert (report.added, report.unchanged) == (2, 1)


async def test_the_configured_dimension_must_match_the_store_column():
    use_case, _, store = parts(doc("doc-a"), embeddings=BagOfWordsEmbedding(dim=32))
    with pytest.raises(KnowledgeIndexMismatchError):
        await use_case.execute()
    assert store.replace_calls == []


async def test_vectors_with_the_wrong_dimension_from_the_provider_are_rejected():
    class Wrong(BagOfWordsEmbedding):
        async def embed_documents(self, texts):
            return [[0.1] * 3 for _ in texts]

    use_case, _, store = parts(doc("doc-a"), embeddings=Wrong())
    with pytest.raises(EmbeddingDimensionError):
        await use_case.execute()
    assert store.documents == {}


async def test_long_documents_are_embedded_in_batches():
    long_body = "# L\n\n" + "\n\n".join(
        " ".join(f"p{i}w{j}" for j in range(100)) for i in range(20)
    )
    use_case, emb, _ = parts(doc("largo", body=long_body), batch_size=2)
    report = await use_case.execute()
    assert report.embedding_calls == len(emb.document_calls) > 1
    assert all(len(call) <= 2 for call in emb.document_calls)
