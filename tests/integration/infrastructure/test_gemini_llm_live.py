"""Prueba MANUAL contra Gemini real (excluida por defecto): `pytest -m external -k llm_live`.

Necesita GEMINI_API_KEY. No imprime el contenido de la respuesta. Antes de cerrar la 07b hay que
ejecutarla también con herramientas (function calling) para confirmar que el modelo configurado lo
admite en *streaming*.
"""

import os

import pytest

from moveeasy.application.assistant.llm import LLMMessage, LLMRequest, LLMRole
from moveeasy.infrastructure.config import get_settings
from moveeasy.infrastructure.gemini_llm import GeminiLLMClient
from moveeasy.infrastructure.gemini_vision import create_gemini_client

pytestmark = [pytest.mark.anyio, pytest.mark.external]


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_external_llm_live_streams_text_and_usage():
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        pytest.skip("GEMINI_API_KEY no definida")
    settings = get_settings()
    llm = GeminiLLMClient(create_gemini_client(key), settings.assistant_llm_model, timeout_s=30)
    request = LLMRequest(
        "Responde en español con una frase corta.",
        (LLMMessage(LLMRole.USER, "¿Para qué sirve el papel de burbujas en una mudanza?"),),
        200,
    )
    chunks = [c async for c in llm.stream(request)]
    assert "".join(c.text for c in chunks).strip()
    assert chunks[-1].usage is not None and chunks[-1].usage.output_tokens > 0
