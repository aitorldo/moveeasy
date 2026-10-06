"""Almacén vectorial sobre pgvector (spec 07a §8, D4, D12) y feedback del asistente (D8).

Reutiliza el motor/pool del resto del backend (no crea uno propio) y cumple RN-22: cada operación
abre una sesión corta y la devuelve al pool al terminar; nada queda retenido durante un stream.

Sin `search_path`: el tipo y el operador van calificados (`extensions.vector`,
`OPERATOR(extensions.<=>)`). El vector viaja como texto `'[0.1,0.2,...]'` y se convierte en SQL;
no hace falta el paquete `pgvector`. Sin índice (D12): búsqueda exacta por distancia coseno.
"""

import time
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from moveeasy.application.assistant.errors import KnowledgeIndexMismatchError
from moveeasy.application.assistant.ports import (
    EmbeddedChunk,
    FeedbackRepository,
    KnowledgeStore,
    StoredDocument,
)
from moveeasy.domain.assistant import AssistantFeedback, KnowledgeChunk
from moveeasy.domain.knowledge import KnowledgeDocument
from moveeasy.infrastructure.persistence.repositories import _translate_db_errors

SessionFactory = async_sessionmaker[AsyncSession]
VERIFY_TTL_SECONDS = 60.0

_COLUMN_DIM = text(
    "SELECT a.atttypmod FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
    "JOIN pg_namespace n ON n.oid = c.relnamespace "
    "WHERE n.nspname = 'moveeasy' AND c.relname = 'knowledge_chunks' AND a.attname = 'embedding'"
)
_STORED_PAIRS = text(
    "SELECT DISTINCT embedding_model, embedding_dim FROM moveeasy.knowledge_chunks LIMIT 2"
)
_SEARCH = text(
    """
    SELECT d.document_id, c.chunk_index, d.title, c.text, d.source_ref, c.section,
           1 - (c.embedding OPERATOR(extensions.<=>) CAST(:q AS extensions.vector)) AS score
    FROM moveeasy.knowledge_chunks c
    JOIN moveeasy.knowledge_documents d ON d.document_id = c.document_id
    WHERE c.embedding_model = :model AND c.embedding_dim = :dim
    ORDER BY c.embedding OPERATOR(extensions.<=>) CAST(:q AS extensions.vector), c.document_id,
             c.chunk_index
    LIMIT :k
    """
)
_INSERT_DOCUMENT = text(
    "INSERT INTO moveeasy.knowledge_documents (document_id, title, source_ref, license, language, "
    "content_hash, embedding_model, embedding_dim, chunk_count, updated_at) VALUES "
    "(:document_id, :title, :source_ref, :license, :language, :content_hash, :model, :dim, "
    ":chunk_count, :updated_at)"
)
_INSERT_CHUNK = text(
    "INSERT INTO moveeasy.knowledge_chunks (document_id, chunk_index, section, text, embedding, "
    "embedding_model, embedding_dim) VALUES (:document_id, :chunk_index, :section, :text, "
    "CAST(:embedding AS extensions.vector), :model, :dim)"
)


def vector_literal(values: Sequence[float]) -> str:
    """`[0.1,0.2,...]`: la forma de texto que entiende pgvector."""
    return "[" + ",".join(f"{v:.8g}" for v in values) + "]"


@_translate_db_errors
class PgVectorKnowledgeStore(KnowledgeStore):
    def __init__(self, session_factory: SessionFactory) -> None:
        self._sessions = session_factory
        self._verified: tuple[str, int, float] | None = None  # (modelo, dimensión, caduca)

    async def list_documents(self) -> dict[str, StoredDocument]:
        async with self._sessions() as session:
            rows = await session.execute(
                text(
                    "SELECT document_id, content_hash, embedding_model, embedding_dim, chunk_count "
                    "FROM moveeasy.knowledge_documents"
                )
            )
            return {r[0]: StoredDocument(r[0], r[1], r[2], r[3], r[4]) for r in rows.all()}

    async def replace_document(
        self,
        document: KnowledgeDocument,
        chunks: Sequence[EmbeddedChunk],
        embedding_model: str,
        embedding_dim: int,
    ) -> None:
        # Una transacción: si cualquier chunk falla, el documento anterior queda intacto
        async with self._sessions() as session, session.begin():
            await session.execute(
                text("DELETE FROM moveeasy.knowledge_documents WHERE document_id = :id"),
                {"id": document.document_id},
            )
            await session.execute(
                _INSERT_DOCUMENT,
                {
                    "document_id": document.document_id,
                    "title": document.title,
                    "source_ref": document.source_ref,
                    "license": document.license,
                    "language": document.language,
                    "content_hash": document.content_hash,
                    "model": embedding_model,
                    "dim": embedding_dim,
                    "chunk_count": len(chunks),
                    "updated_at": datetime.now(UTC),
                },
            )
            if chunks:
                await session.execute(
                    _INSERT_CHUNK,
                    [
                        {
                            "document_id": document.document_id,
                            "chunk_index": c.chunk_index,
                            "section": c.section,
                            "text": c.text,
                            "embedding": vector_literal(c.embedding),
                            "model": embedding_model,
                            "dim": embedding_dim,
                        }
                        for c in chunks
                    ],
                )
        self._verified = None  # el contenido cambió: se vuelve a comprobar

    async def delete_document(self, document_id: str) -> bool:
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                text(
                    "DELETE FROM moveeasy.knowledge_documents WHERE document_id = :id "
                    "RETURNING document_id"
                ),
                {"id": document_id},
            )
            deleted = result.first() is not None
        self._verified = None
        return deleted

    async def verify_dimension(self, embedding_dim: int) -> None:
        async with self._sessions() as session:
            column_dim = (await session.execute(_COLUMN_DIM)).scalar_one_or_none()
        if column_dim != embedding_dim:
            raise KnowledgeIndexMismatchError

    async def verify(self, embedding_model: str, embedding_dim: int) -> None:
        """La columna y los chunks guardados deben coincidir con la configuración (D3, spec 8)."""
        async with self._sessions() as session:
            column_dim = (await session.execute(_COLUMN_DIM)).scalar_one_or_none()
            pairs = (await session.execute(_STORED_PAIRS)).all()
        if column_dim != embedding_dim:
            raise KnowledgeIndexMismatchError
        if any((model, dim) != (embedding_model, embedding_dim) for model, dim in pairs):
            raise KnowledgeIndexMismatchError
        self._verified = (embedding_model, embedding_dim, time.monotonic() + VERIFY_TTL_SECONDS)

    def _is_verified(self, model: str, dim: int) -> bool:
        v = self._verified
        return v is not None and v[0] == model and v[1] == dim and time.monotonic() < v[2]

    async def search(
        self,
        query_embedding: Sequence[float],
        top_k: int,
        min_score: float,
        embedding_model: str,
        embedding_dim: int,
    ) -> list[KnowledgeChunk]:
        """Rechaza buscar si el modelo o la dimensión no coinciden (comprobación cacheada 60 s);
        después, UNA consulta, ordenada por similitud y con desempate determinista."""
        if len(query_embedding) != embedding_dim:
            raise KnowledgeIndexMismatchError
        if not self._is_verified(embedding_model, embedding_dim):
            await self.verify(embedding_model, embedding_dim)
        async with self._sessions() as session:
            rows = await session.execute(
                _SEARCH,
                {
                    "q": vector_literal(query_embedding),
                    "model": embedding_model,
                    "dim": embedding_dim,
                    "k": top_k,
                },
            )
            found = rows.all()
        return [
            KnowledgeChunk(
                chunk_id=f"{r[0]}:{r[1]}",
                document_id=r[0],
                title=r[2],
                text=r[3],
                source_ref=r[4],
                section=r[5],
                score=float(r[6]),
            )
            for r in found
            if float(r[6]) >= min_score
        ]


@_translate_db_errors
class SqlFeedbackRepository(FeedbackRepository):
    """Solo metadatos (D8). Una valoración por usuario y mensaje: valorar de nuevo la sustituye."""

    def __init__(self, session_factory: SessionFactory) -> None:
        self._sessions = session_factory

    async def add(self, feedback: AssistantFeedback) -> None:
        async with self._sessions() as session, session.begin():
            await session.execute(
                text(
                    "INSERT INTO moveeasy.assistant_feedback "
                    "(user_id, message_id, rating, route, created_at) "
                    "VALUES (:user_id, :message_id, :rating, :route, :created_at) "
                    "ON CONFLICT (user_id, message_id) DO UPDATE "
                    "SET rating = EXCLUDED.rating, route = EXCLUDED.route, "
                    "created_at = EXCLUDED.created_at"
                ),
                {
                    "user_id": feedback.user_id,
                    "message_id": feedback.message_id,
                    "rating": feedback.rating.value,
                    "route": feedback.route,
                    "created_at": feedback.created_at,
                },
            )
