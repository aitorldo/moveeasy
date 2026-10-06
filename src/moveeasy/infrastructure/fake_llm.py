"""LLM *fake* de dev (spec 07a D-A9): determinista y sin red ni clave.

No es un modelo: devuelve una respuesta de plantilla que deja claro que es simulada, para ejercitar
el flujo completo (SSE, cuota, citas) en local. No se usa en pro.
"""

from collections.abc import AsyncIterator

from moveeasy.application.assistant.llm import LLMChunk, LLMClient, LLMRequest, LLMRole
from moveeasy.domain.assistant import Usage

FAKE_ANSWER = (
    "Respuesta simulada del entorno de desarrollo (sin IA real). "
    "En producción aquí respondería el asistente con la documentación de MoveEasy."
)


class FakeLLMClient(LLMClient):
    async def stream(self, request: LLMRequest) -> AsyncIterator[LLMChunk]:
        words = FAKE_ANSWER.split(" ")
        for index, word in enumerate(words):
            yield LLMChunk(word if index == len(words) - 1 else f"{word} ")
        asked = sum(len(m.text) for m in request.messages if m.role is LLMRole.USER)
        yield LLMChunk(usage=Usage(asked // 4, len(FAKE_ANSWER) // 4))
