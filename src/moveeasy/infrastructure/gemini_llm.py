"""Cliente de generación con Gemini en *streaming* (spec 07a §5, 07a-RN-19/21/23).

Traduce `LLMRequest` al SDK `google-genai` (texto y, para la 07b, function calling) y los errores
del proveedor a `AssistantUnavailableError`, sin su mensaje. No reintenta: un reintento tras haber
emitido texto duplicaría la respuesta, y reintentar gasta el límite del nivel gratuito.
"""

import asyncio
import base64
import logging
from collections.abc import AsyncIterator, Sequence
from typing import Any
from uuid import uuid4

from google import genai
from google.genai import types

from moveeasy.application.assistant.llm import (
    LLMChunk,
    LLMClient,
    LLMMessage,
    LLMRequest,
    LLMRole,
    ToolCall,
)
from moveeasy.domain.assistant import Usage
from moveeasy.infrastructure.gemini_errors import provider_status, translate_provider_error

logger = logging.getLogger("moveeasy.assistant.llm")


# Los identificadores de llamada que inventamos (el proveedor no siempre los da) llevan este
# prefijo y NO se reenvían; los del proveedor sí. La firma de pensamiento (Gemini 3: obligatoria
# al devolver una llamada a función en el mismo turno) viaja codificada dentro del `call_id`
# opaco del puerto, sin cambiar el puerto `LLMClient` de la 07a.
GENERATED_ID_PREFIX = "gen-"
_SIGNATURE_SEPARATOR = "~"


def _encode_call_id(call_id: str, signature: bytes | None) -> str:
    if not signature:
        return call_id
    return f"{call_id}{_SIGNATURE_SEPARATOR}{base64.urlsafe_b64encode(signature).decode('ascii')}"


def _decode_call_id(encoded: str) -> tuple[str | None, bytes | None]:
    """(id del proveedor o None si lo inventamos nosotros, firma de pensamiento o None)."""
    call_id, _, signature = encoded.partition(_SIGNATURE_SEPARATOR)
    raw = base64.urlsafe_b64decode(signature.encode("ascii")) if signature else None
    return (None if call_id.startswith(GENERATED_ID_PREFIX) else call_id), raw


def _content(message: LLMMessage) -> types.Content:
    if message.role is LLMRole.TOOL:
        provider_id, _ = _decode_call_id(message.tool_call_id or "")
        response = types.FunctionResponse(
            id=provider_id, name=message.tool_name or "tool", response={"result": message.text}
        )
        return types.Content(role="user", parts=[types.Part(function_response=response)])
    if message.role is LLMRole.ASSISTANT:
        parts = [types.Part(text=message.text)] if message.text else []
        for c in message.tool_calls:
            provider_id, signature = _decode_call_id(c.call_id)
            call = types.FunctionCall(id=provider_id, name=c.name, args=dict(c.args))
            parts.append(types.Part(function_call=call, thought_signature=signature))
        return types.Content(role="model", parts=parts)
    return types.Content(role="user", parts=[types.Part(text=message.text)])


def build_contents(messages: Sequence[LLMMessage]) -> list[types.Content]:
    """Turnos para Gemini: los resultados de varias llamadas del mismo turno van JUNTOS en un único
    turno de usuario y los turnos consecutivos del mismo rol se unen (la API los quiere alternados).
    Los turnos vacíos (una respuesta fallida sin texto) se omiten."""
    contents: list[types.Content] = []
    for message in messages:
        content = _content(message)
        if not content.parts:
            continue
        if contents and contents[-1].role == content.role:
            merged = [*(contents[-1].parts or []), *content.parts]
            contents[-1] = types.Content(role=content.role, parts=merged)
        else:
            contents.append(content)
    return contents


def build_config(request: LLMRequest) -> types.GenerateContentConfig:
    tools: list[types.Tool] | None = None
    if request.tools:
        declarations = [
            types.FunctionDeclaration(
                name=t.name,
                description=t.description,
                parameters_json_schema=dict(t.input_schema),
            )
            for t in request.tools
        ]
        tools = [types.Tool(function_declarations=declarations)]
    return types.GenerateContentConfig(
        system_instruction=request.system_prompt,
        max_output_tokens=request.max_output_tokens,
        tools=tools,  # type: ignore[arg-type]
        # El bucle de herramientas lo gobierna el agente, no el SDK
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )


class GeminiLLMClient(LLMClient):
    def __init__(self, client: genai.Client, model: str, *, timeout_s: float) -> None:
        self._client, self._model, self._timeout = client, model, timeout_s

    async def stream(self, request: LLMRequest) -> AsyncIterator[LLMChunk]:
        contents: Any = build_contents(request.messages)
        config = build_config(request)
        usage: Usage | None = None
        try:
            async with asyncio.timeout(self._timeout):
                stream = await self._client.aio.models.generate_content_stream(
                    model=self._model, contents=contents, config=config
                )
                async for chunk in stream:
                    meta = chunk.usage_metadata
                    if meta is not None:  # acumulado: vale el último
                        usage = Usage(
                            meta.prompt_token_count or 0, meta.candidates_token_count or 0
                        )
                    calls = tuple(_calls_of(chunk))
                    text = "".join(p.text for p in _parts(chunk) if p.text and not p.thought)
                    if text or calls:
                        yield LLMChunk(text=text, tool_calls=calls)
        except Exception as exc:
            if isinstance(exc, asyncio.CancelledError):
                raise
            logger.warning("llm_failed status=%s type=%s", provider_status(exc), type(exc).__name__)
            raise translate_provider_error(exc) from None
        if usage is not None:
            yield LLMChunk(usage=usage)


def _calls_of(chunk: Any) -> list[ToolCall]:
    """Llamadas a función del fragmento, con su firma de pensamiento si la hay."""
    found: list[ToolCall] = []
    for part in _parts(chunk):
        call = getattr(part, "function_call", None)
        if call is not None:
            call_id = call.id or f"{GENERATED_ID_PREFIX}{uuid4().hex[:8]}"
            signature = getattr(part, "thought_signature", None)
            found.append(
                ToolCall(
                    _encode_call_id(call_id, signature), call.name or "", dict(call.args or {})
                )
            )
    return found


def _parts(chunk: Any) -> list[Any]:
    candidates = chunk.candidates or []
    if not candidates or candidates[0].content is None:
        return []
    return list(candidates[0].content.parts or [])
