"""Embedder *fake* de dev (spec 07a D-A9): determinista y sin red.

*Feature hashing* de palabras a `dimension` componentes, con signo, normalizado a norma 1. Sirve
para ejercitar el flujo y para tests estables: **no es semántico**, solo comparte vocabulario. Por
eso `is_fake` es verdadero y `make ingest-supabase` se niega a usarlo.
"""

import hashlib
import math
import re
from collections.abc import Sequence

from moveeasy.application.assistant.ports import EmbeddingClient

FAKE_MODEL = "fake-hash-768"
_WORD = re.compile(r"\w+", re.UNICODE)


class HashingEmbeddingClient(EmbeddingClient):
    def __init__(self, dimension: int = 768) -> None:
        self._dimension = dimension

    @property
    def model(self) -> str:
        return FAKE_MODEL

    @property
    def dimension(self) -> int:
        return self._dimension

    @property
    def is_fake(self) -> bool:
        return True

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self._dimension
        for word in _WORD.findall(text.lower()):
            digest = hashlib.sha256(word.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self._dimension
            vector[index] += 1.0 if digest[4] % 2 == 0 else -1.0
        norm = math.sqrt(sum(v * v for v in vector))
        if norm == 0:
            vector[0] = 1.0  # texto sin palabras: vector unitario fijo
            return vector
        return [v / norm for v in vector]

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._vector(text)
