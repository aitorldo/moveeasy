"""Embeddings con Gemini (Google AI Studio), spec 07a D3.

`gemini-embedding-001` con `output_dimensionality=768`, `RETRIEVAL_DOCUMENT` al indexar y
`RETRIEVAL_QUERY` al consultar, y normalización L2 (obligatoria con dimensiones distintas de 3072).
Los errores del proveedor se traducen a `AssistantUnavailableError` (sin el mensaje original).
"""

import asyncio
import logging
import math
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from google import genai
from google.genai import types

from moveeasy.application.assistant.ports import EmbeddingClient
from moveeasy.infrastructure.gemini_errors import (
    is_retryable,
    provider_status,
    translate_provider_error,
)

logger = logging.getLogger("moveeasy.embeddings")

TASK_DOCUMENT = "RETRIEVAL_DOCUMENT"
TASK_QUERY = "RETRIEVAL_QUERY"
BATCH_SIZE = 50
TIMEOUT_SECONDS = 30.0
RETRY_BACKOFF_SECONDS = 2.0
MAX_ATTEMPTS = 3


def l2_normalize(vector: Sequence[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vector))
    return [v / norm for v in vector] if norm > 0 else list(vector)


class GeminiEmbeddingClient(EmbeddingClient):
    def __init__(
        self,
        client: genai.Client,
        model: str,
        dimension: int,
        *,
        batch_size: int = BATCH_SIZE,
        attempts: int = MAX_ATTEMPTS,
        timeout_s: float = TIMEOUT_SECONDS,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._client, self._model, self._dimension = client, model, dimension
        self._batch_size, self._attempts, self._timeout = batch_size, attempts, timeout_s
        self._sleep = sleep

    @property
    def model(self) -> str:
        return self._model

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def is_fake(self) -> bool:
        return False

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            vectors += await self._embed(
                list(texts[start : start + self._batch_size]), TASK_DOCUMENT
            )
        return vectors

    async def embed_query(self, text: str) -> list[float]:
        if not text.strip():
            raise ValueError("consulta vacía")
        return (await self._embed([text], TASK_QUERY))[0]

    async def _embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        config = types.EmbedContentConfig(
            task_type=task_type, output_dimensionality=self._dimension
        )
        contents: Any = texts  # el SDK admite `list[str]`; mypy no ve la invariancia de listas
        for attempt in range(1, self._attempts + 1):
            try:
                response: Any = await asyncio.wait_for(
                    self._client.aio.models.embed_content(
                        model=self._model, contents=contents, config=config
                    ),
                    timeout=self._timeout,
                )
                break
            except Exception as exc:
                if attempt < self._attempts and is_retryable(exc):
                    await self._sleep(RETRY_BACKOFF_SECONDS * attempt)
                    continue
                # Solo el código de estado: nunca el mensaje del proveedor
                logger.warning(
                    "embedding_failed status=%s type=%s", provider_status(exc), type(exc).__name__
                )
                raise translate_provider_error(exc) from None
        embeddings = list(response.embeddings or [])
        values = [list(e.values or []) for e in embeddings]
        if len(values) != len(texts) or any(len(v) != self._dimension for v in values):
            logger.warning("embedding_bad_shape expected=%d got=%d", len(texts), len(values))
            raise translate_provider_error(RuntimeError("forma inesperada")) from None
        return [l2_normalize(v) for v in values]
