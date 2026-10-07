"""Prueba MANUAL contra Gemini real (excluida por defecto): `pytest -m external -k llm_live`.

Necesita GEMINI_API_KEY. No imprime el contenido de la respuesta. Antes de cerrar la 07b hay que
ejecutarla también con herramientas (function calling) para confirmar que el modelo configurado lo
admite en *streaming*.
"""

import os

import pytest

from moveeasy.application.assistant.llm import LLMMessage, LLMRequest, LLMRole
from moveeasy.infrastructure.gemini_llm import GeminiLLMClient
from moveeasy.infrastructure.gemini_vision import create_gemini_client

pytestmark = [pytest.mark.anyio, pytest.mark.external]

# La fixture autouse `_isolated_env` (tests/conftest.py) borra estas variables antes de cada test:
# se leen AQUÍ, al importar el módulo, para que las pruebas manuales vean la clave y el modelo.
API_KEY = os.environ.get("GEMINI_API_KEY")
LLM_MODEL = os.environ.get("ASSISTANT_LLM_MODEL") or "gemini-3.5-flash-lite"


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_external_llm_live_streams_text_and_usage():
    key = API_KEY
    if not key:
        pytest.skip("GEMINI_API_KEY no definida")
    llm = GeminiLLMClient(create_gemini_client(key), LLM_MODEL, timeout_s=30)
    request = LLMRequest(
        "Responde en español con una frase corta.",
        (LLMMessage(LLMRole.USER, "¿Para qué sirve el papel de burbujas en una mudanza?"),),
        200,
    )
    chunks = [c async for c in llm.stream(request)]
    assert "".join(c.text for c in chunks).strip()
    assert chunks[-1].usage is not None and chunks[-1].usage.output_tokens > 0


async def test_external_llm_live_function_calling_round_trip_with_streaming():
    """07b-D-B11: ¿el modelo configurado admite function calling con streaming? Una ida y vuelta
    completa: el modelo pide `list_rooms`, se le devuelve un resultado y responde con él. Ejecutar
    ANTES de dar por buena la 07b en pro; si falla, probar ASSISTANT_LLM_MODEL=gemini-3.8-flash."""
    from moveeasy.application.assistant.llm import LLMMessage, LLMRequest, LLMRole
    from moveeasy.application.assistant.tools import ToolSpec

    key = API_KEY
    if not key:
        pytest.skip("GEMINI_API_KEY no definida")
    llm = GeminiLLMClient(create_gemini_client(key), LLM_MODEL, timeout_s=60)
    spec = ToolSpec(
        "list_rooms",
        "Lista las habitaciones del usuario con su número de objetos.",
        {"type": "object", "properties": {}, "additionalProperties": False},
    )
    system = "Responde en español. Para saber las habitaciones del usuario usa list_rooms."
    question = LLMMessage(
        LLMRole.USER, "¿Qué habitaciones tengo y cuántos objetos hay en cada una?"
    )
    first = [c async for c in llm.stream(LLMRequest(system, (question,), 300, (spec,)))]
    calls = [call for chunk in first for call in chunk.tool_calls]
    assert calls and calls[0].name == "list_rooms", "el modelo no pidió la herramienta"

    result = '{"ok": true, "data": {"rooms": [{"name": "Salón", "object_count": 7}]}}'
    history = (
        question,
        LLMMessage(LLMRole.ASSISTANT, "", tuple(calls)),
        LLMMessage(LLMRole.TOOL, result, tool_call_id=calls[0].call_id, tool_name="list_rooms"),
    )
    second = [c async for c in llm.stream(LLMRequest(system, history, 300, (spec,)))]
    answer = "".join(c.text for c in second)
    assert "Salón" in answer and "7" in answer
