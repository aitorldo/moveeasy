"""Dobles en memoria del asistente (spec 07a §12.1): sin red, sin BD, deterministas."""

import math
import re
from collections.abc import AsyncIterator, Callable, Mapping, Sequence
from typing import Any

from moveeasy.application.assistant.errors import KnowledgeIndexMismatchError
from moveeasy.application.assistant.llm import LLMChunk, LLMClient, LLMRequest
from moveeasy.application.assistant.ports import (
    AssistantAgent,
    AssistantRequest,
    EmbeddedChunk,
    EmbeddingClient,
    FeedbackRepository,
    FieldHelpCatalog,
    KnowledgeStore,
    StoredDocument,
)
from moveeasy.application.assistant.rag import ContextRetriever
from moveeasy.application.assistant.tools import (
    AssistantTool,
    ToolContext,
    ToolResult,
    ToolSpec,
    ToolSuccess,
)
from moveeasy.domain.assistant import (
    AssistantAnswerEvent,
    AssistantFeedback,
    FieldHelp,
    KnowledgeChunk,
)
from moveeasy.domain.knowledge import KnowledgeDocument

DIM = 16


class InMemoryFieldHelpCatalog(FieldHelpCatalog):
    def __init__(self, helps: Sequence[FieldHelp] = (), extra_routes: Sequence[str] = ()) -> None:
        self._helps = list(helps)
        self._extra = list(extra_routes)

    def get(self, route: str, field_id: str) -> FieldHelp | None:
        return next((h for h in self._helps if h.route == route and h.field_id == field_id), None)

    def list_for_route(self, route: str) -> tuple[FieldHelp, ...]:
        return tuple(h for h in self._helps if h.route == route)

    def known_routes(self) -> Mapping[str, frozenset[str]]:
        routes: dict[str, set[str]] = {r: set() for r in self._extra}
        for h in self._helps:
            routes.setdefault(h.route, set()).add(h.field_id)
        return {route: frozenset(ids) for route, ids in routes.items()}


class ScriptedAgent(AssistantAgent):
    """Emite los eventos indicados (o lanza el error) y guarda las peticiones recibidas."""

    def __init__(self, events: Sequence[AssistantAnswerEvent] = (), error: Exception | None = None):
        self.events, self.error = list(events), error
        self.requests: list[AssistantRequest] = []

    async def stream_answer(self, request: AssistantRequest) -> AsyncIterator[AssistantAnswerEvent]:
        self.requests.append(request)
        for event in self.events:
            yield event
        if self.error is not None:
            raise self.error


class ScriptedLLM(LLMClient):
    """Cada llamada a `stream` consume un guion: lista de fragmentos o una excepción."""

    def __init__(self, *scripts: Sequence[LLMChunk] | Exception) -> None:
        self.scripts = list(scripts)
        self.requests: list[LLMRequest] = []

    async def stream(self, request: LLMRequest) -> AsyncIterator[LLMChunk]:
        self.requests.append(request)
        script = self.scripts.pop(0) if self.scripts else [LLMChunk("ok")]
        if isinstance(script, Exception):
            raise script
        for item in script:
            if isinstance(item, Exception):
                raise item
            yield item


def _tokens(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


class BagOfWordsEmbedding(EmbeddingClient):
    """Embedding determinista por *hashing* de palabras (solo para tests de application)."""

    def __init__(self, model: str = "fake-test", dim: int = DIM, is_fake: bool = True) -> None:
        self._model, self._dim, self._fake = model, dim, is_fake
        self.document_calls: list[list[str]] = []
        self.query_calls: list[str] = []

    @property
    def model(self) -> str:
        return self._model

    @property
    def dimension(self) -> int:
        return self._dim

    @property
    def is_fake(self) -> bool:
        return self._fake

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self._dim
        for word in _tokens(text):
            vector[sum(map(ord, word)) % self._dim] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        self.document_calls.append(list(texts))
        return [self._vector(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        self.query_calls.append(text)
        return self._vector(text)


class InMemoryKnowledgeStore(KnowledgeStore):
    def __init__(self) -> None:
        self.documents: dict[str, tuple[KnowledgeDocument, str, int, list[EmbeddedChunk]]] = {}
        self.search_calls = 0
        self.replace_calls: list[str] = []
        self.fail_on_replace: str | None = None  # id del documento cuyo guardado falla

    async def list_documents(self) -> dict[str, StoredDocument]:
        return {
            doc_id: StoredDocument(doc_id, d.content_hash, model, dim, len(chunks))
            for doc_id, (d, model, dim, chunks) in self.documents.items()
        }

    async def replace_document(self, document, chunks, embedding_model, embedding_dim) -> None:
        if self.fail_on_replace == document.document_id:
            raise RuntimeError("fallo simulado")
        self.replace_calls.append(document.document_id)
        self.documents[document.document_id] = (
            document,
            embedding_model,
            embedding_dim,
            list(chunks),
        )

    async def delete_document(self, document_id: str) -> bool:
        return self.documents.pop(document_id, None) is not None

    column_dim: int = DIM

    async def verify_dimension(self, embedding_dim: int) -> None:
        if embedding_dim != self.column_dim:
            raise KnowledgeIndexMismatchError

    async def verify(self, embedding_model: str, embedding_dim: int) -> None:
        for _, model, dim, _ in self.documents.values():
            if (model, dim) != (embedding_model, embedding_dim):
                raise KnowledgeIndexMismatchError

    async def search(self, query_embedding, top_k, min_score, embedding_model, embedding_dim):
        self.search_calls += 1
        await self.verify(embedding_model, embedding_dim)
        found: list[KnowledgeChunk] = []
        for doc, _, _, chunks in self.documents.values():
            for c in chunks:
                score = sum(a * b for a, b in zip(query_embedding, c.embedding, strict=False))
                if score >= min_score:
                    found.append(
                        KnowledgeChunk(
                            f"{doc.document_id}:{c.chunk_index}",
                            doc.document_id,
                            doc.title,
                            c.text,
                            doc.source_ref,
                            c.section,
                            score,
                        )  # fmt: skip
                    )
        return sorted(found, key=lambda k: -k.score)[:top_k]


class InMemoryFeedbackRepository(FeedbackRepository):
    def __init__(self) -> None:
        self.items: list[AssistantFeedback] = []

    async def add(self, feedback: AssistantFeedback) -> None:
        self.items.append(feedback)


class EchoTool(AssistantTool):
    """Herramienta de prueba (AC-12): registrarla no exige tocar `AskAssistant` ni el agente."""

    def __init__(self, name: str = "echo", schema: Mapping[str, Any] | None = None) -> None:
        self._spec = ToolSpec(
            name, "Devuelve lo recibido", schema or {"type": "object", "properties": {}}
        )
        self.calls: list[tuple[ToolContext, Mapping[str, Any]]] = []

    @property
    def spec(self) -> ToolSpec:
        return self._spec

    async def execute(self, context: ToolContext, args: Mapping[str, Any]) -> ToolResult:
        self.calls.append((context, args))
        return ToolSuccess({"echo": dict(args)})


Hook = Callable[[], None]


class StubRetriever(ContextRetriever):
    """Recuperador con resultado fijo (o error) para probar el agente y la API sin almacén."""

    def __init__(self, chunks: Sequence[KnowledgeChunk] = (), error: Exception | None = None):
        self.chunks, self.error, self.queries = list(chunks), error, []

    async def retrieve(self, query: str) -> list[KnowledgeChunk]:
        self.queries.append(query)
        if self.error:
            raise self.error
        return list(self.chunks)
