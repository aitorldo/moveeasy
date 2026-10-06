"""Puertos del asistente (spec 07a §5). Las implementaciones viven en `infrastructure`."""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from uuid import UUID

from moveeasy.domain.assistant import (
    AssistantAnswerEvent,
    AssistantFeedback,
    Conversation,
    FieldHelp,
    KnowledgeChunk,
    ScreenContext,
)
from moveeasy.domain.knowledge import KnowledgeDocument


@dataclass(frozen=True)
class AssistantRequest:
    """Lo que recibe el agente: todo ya validado. El cliente nunca aporta `user_id` ni roles
    `system`/`tool` (RN-03)."""

    conversation: Conversation
    screen: ScreenContext
    user_id: UUID
    request_id: str
    field_help: FieldHelp | None = None  # ayuda del `field_id` enfocado (RN-07)
    route_help: tuple[FieldHelp, ...] = ()  # ayudas de la ruta, contexto adicional (RN-09)
    default_move_id: UUID | None = None  # mudanza de la pantalla ya validada (07b)


class AssistantAgent(ABC):
    @abstractmethod
    def stream_answer(self, request: AssistantRequest) -> AsyncIterator[AssistantAnswerEvent]:
        """Emite `token`, `citation`, `tool_status` y un `done` final. Los fallos previos al primer
        evento se lanzan como excepciones de application (el endpoint las convierte en HTTP)."""


class EmbeddingClient(ABC):
    @property
    @abstractmethod
    def model(self) -> str:
        """Identificador del modelo (se guarda en cada chunk)."""

    @property
    @abstractmethod
    def dimension(self) -> int: ...

    @property
    @abstractmethod
    def is_fake(self) -> bool:
        """El embedder de dev no es semántico: `ingest-supabase` se niega a usarlo."""

    @abstractmethod
    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embeddings para INDEXAR (`RETRIEVAL_DOCUMENT`), normalizados, de `dimension`."""

    @abstractmethod
    async def embed_query(self, text: str) -> list[float]:
        """Embedding de una CONSULTA (`RETRIEVAL_QUERY`), normalizado."""


@dataclass(frozen=True)
class StoredDocument:
    """Lo que la ingesta necesita saber de un documento ya guardado."""

    document_id: str
    content_hash: str
    embedding_model: str
    embedding_dim: int
    chunk_count: int


@dataclass(frozen=True)
class EmbeddedChunk:
    chunk_index: int
    section: str
    text: str
    embedding: tuple[float, ...] = field(repr=False)


class KnowledgeStore(ABC):
    @abstractmethod
    async def list_documents(self) -> dict[str, StoredDocument]: ...

    @abstractmethod
    async def replace_document(
        self,
        document: KnowledgeDocument,
        chunks: Sequence[EmbeddedChunk],
        embedding_model: str,
        embedding_dim: int,
    ) -> None:
        """Sustituye ATÓMICAMENTE el documento y sus chunks (todo o nada)."""

    @abstractmethod
    async def delete_document(self, document_id: str) -> bool: ...

    @abstractmethod
    async def search(
        self,
        query_embedding: Sequence[float],
        top_k: int,
        min_score: float,
        embedding_model: str,
        embedding_dim: int,
    ) -> list[KnowledgeChunk]:
        """Una sola consulta, por similitud coseno descendente. `KnowledgeIndexMismatchError` si el
        modelo o la dimensión guardados no coinciden con los indicados."""

    @abstractmethod
    async def verify(self, embedding_model: str, embedding_dim: int) -> None:
        """Lanza `KnowledgeIndexMismatchError` si la columna o los chunks no coinciden."""

    @abstractmethod
    async def verify_dimension(self, embedding_dim: int) -> None:
        """Solo la columna: la ingesta puede reemplazar chunks de otro modelo, pero no escribir
        vectores de otra dimensión. `KnowledgeIndexMismatchError` si no coincide."""


class KnowledgeSource(ABC):
    @abstractmethod
    def load_all(self) -> list[KnowledgeDocument]:
        """Lee y valida los documentos. `KnowledgeValidationError` (sin cambios parciales)."""


class FieldHelpCatalog(ABC):
    @abstractmethod
    def get(self, route: str, field_id: str) -> FieldHelp | None: ...

    @abstractmethod
    def list_for_route(self, route: str) -> tuple[FieldHelp, ...]: ...

    @abstractmethod
    def known_routes(self) -> Mapping[str, frozenset[str]]:
        """Plantilla de ruta → identificadores de campo (puede ser vacío)."""


class FeedbackRepository(ABC):
    @abstractmethod
    async def add(self, feedback: AssistantFeedback) -> None:
        """Guarda SOLO metadatos (D8): valoración, ruta, fecha y `user_id`; nunca contenido."""
