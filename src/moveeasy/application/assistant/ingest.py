"""`IngestKnowledge` (spec 07a §8): lee, valida, trocea, embebe y guarda de forma IDEMPOTENTE.

- Un documento no cambia si coinciden su `content_hash`, el modelo y la dimensión guardados: no se
  re-embebe (AC-11). Cambiar de modelo o de dimensión lo invalida todo.
- Validación previa de TODOS los documentos: si alguno es inválido la ingesta aborta sin escribir
  nada (`KnowledgeValidationError`).
- Cada documento se reemplaza de forma atómica en el almacén (todo o nada).
- Los documentos que desaparecen de la fuente solo se borran con `prune=True` (flag explícito).
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from moveeasy.application.assistant.ports import (
    EmbeddedChunk,
    EmbeddingClient,
    KnowledgeSource,
    KnowledgeStore,
)
from moveeasy.domain.knowledge import KnowledgeDocument, split_into_chunks

logger = logging.getLogger("moveeasy.ingest")
EMBED_BATCH_SIZE = 32


@dataclass(frozen=True)
class IngestReport:
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    removed: int = 0
    orphaned: int = 0  # guardados pero ya no están en la fuente (no se borran sin `prune`)
    embedding_calls: int = 0

    @property
    def changed(self) -> bool:
        return bool(self.added or self.updated or self.removed)


class EmbeddingDimensionError(ValueError):
    """El proveedor devolvió vectores de otra dimensión que la configurada."""


class IngestKnowledge:
    def __init__(
        self,
        source: KnowledgeSource,
        embeddings: EmbeddingClient,
        store: KnowledgeStore,
        *,
        batch_size: int = EMBED_BATCH_SIZE,
    ) -> None:
        self._source, self._embeddings, self._store = source, embeddings, store
        self._batch_size = batch_size

    async def execute(self, *, prune: bool = False) -> IngestReport:
        documents = self._source.load_all()  # valida todo ANTES de tocar nada
        model, dim = self._embeddings.model, self._embeddings.dimension
        await self._store.verify_dimension(dim)
        stored = await self._store.list_documents()
        added = updated = unchanged = calls = 0
        for doc in documents:
            previous = stored.get(doc.document_id)
            if (
                previous is not None
                and previous.content_hash == doc.content_hash
                and (previous.embedding_model, previous.embedding_dim) == (model, dim)
            ):
                unchanged += 1
                continue
            chunks, used = await self._embed(doc)
            calls += used
            await self._store.replace_document(doc, chunks, model, dim)
            if previous is None:
                added += 1
            else:
                updated += 1
            logger.info("ingest_document id=%s chunks=%d action=%s", doc.document_id, len(chunks),
                        "added" if previous is None else "updated")  # fmt: skip
        removed = orphaned = 0
        known = {d.document_id for d in documents}
        for stale in sorted(set(stored) - known):
            if prune:
                removed += int(await self._store.delete_document(stale))
            else:
                orphaned += 1
        return IngestReport(added, updated, unchanged, removed, orphaned, calls)

    async def _embed(self, doc: KnowledgeDocument) -> tuple[list[EmbeddedChunk], int]:
        pieces = split_into_chunks(doc)
        texts = [p.embedding_text(doc.title) for p in pieces]
        vectors: list[list[float]] = []
        calls = 0
        for start in range(0, len(texts), self._batch_size):
            batch: Sequence[str] = texts[start : start + self._batch_size]
            vectors += await self._embeddings.embed_documents(batch)
            calls += 1
        dim = self._embeddings.dimension
        if len(vectors) != len(pieces) or any(len(v) != dim for v in vectors):
            raise EmbeddingDimensionError("el proveedor devolvió vectores con otra dimensión")
        return [
            EmbeddedChunk(p.index, p.section, p.text, tuple(v))
            for p, v in zip(pieces, vectors, strict=True)
        ], calls
