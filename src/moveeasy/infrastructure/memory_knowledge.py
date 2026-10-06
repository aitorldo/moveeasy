"""Almacén de conocimiento en memoria (spec 07a §12.4): para evaluar la recuperación con embeddings
reales SIN tocar ninguna base de datos. Búsqueda exacta por similitud coseno (vectores L2)."""

from collections.abc import Sequence

from moveeasy.application.assistant.errors import KnowledgeIndexMismatchError
from moveeasy.application.assistant.ports import EmbeddedChunk, KnowledgeStore, StoredDocument
from moveeasy.domain.assistant import KnowledgeChunk
from moveeasy.domain.knowledge import KnowledgeDocument


class InMemoryKnowledgeStore(KnowledgeStore):
    def __init__(self) -> None:
        self._docs: dict[str, tuple[KnowledgeDocument, str, int, list[EmbeddedChunk]]] = {}

    async def list_documents(self) -> dict[str, StoredDocument]:
        return {
            doc_id: StoredDocument(doc_id, doc.content_hash, model, dim, len(chunks))
            for doc_id, (doc, model, dim, chunks) in self._docs.items()
        }

    async def replace_document(
        self,
        document: KnowledgeDocument,
        chunks: Sequence[EmbeddedChunk],
        embedding_model: str,
        embedding_dim: int,
    ) -> None:
        self._docs[document.document_id] = (document, embedding_model, embedding_dim, list(chunks))

    async def delete_document(self, document_id: str) -> bool:
        return self._docs.pop(document_id, None) is not None

    async def verify(self, embedding_model: str, embedding_dim: int) -> None:
        for _, model, dim, _ in self._docs.values():
            if (model, dim) != (embedding_model, embedding_dim):
                raise KnowledgeIndexMismatchError

    async def verify_dimension(self, embedding_dim: int) -> None:
        return None

    async def search(
        self,
        query_embedding: Sequence[float],
        top_k: int,
        min_score: float,
        embedding_model: str,
        embedding_dim: int,
    ) -> list[KnowledgeChunk]:
        await self.verify(embedding_model, embedding_dim)
        found: list[KnowledgeChunk] = []
        for doc, _, _, chunks in self._docs.values():
            for chunk in chunks:
                similarity = sum(
                    a * b for a, b in zip(query_embedding, chunk.embedding, strict=True)
                )
                if similarity >= min_score:
                    found.append(
                        KnowledgeChunk(
                            f"{doc.document_id}:{chunk.chunk_index}",
                            doc.document_id,
                            doc.title,
                            chunk.text,
                            doc.source_ref,
                            chunk.section,
                            similarity,
                        )
                    )
        return sorted(found, key=lambda c: (-c.score, c.chunk_id))[:top_k]
