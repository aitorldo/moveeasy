"""Cliente de generación con Gemini en *streaming* (spec 07a §5, 07a-RN-19/21/23).

Traduce `LLMRequest` al SDK `google-genai` (texto y, para la 07b, function calling) y los errores
del proveedor a `AssistantUnavailableError`, sin su mensaje. No reintenta: un reintento tras haber
emitido texto duplicaría la respuesta, y reintentar gasta el límite del nivel gratuito.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Any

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


def _content(message: LLMMessage) -> types.Content:
    if message.role is LLMRole.TOOL:
        part = types.Part.from_function_response(
            name=message.tool_name or "tool", response={"result": message.text}
        )
        return types.Content(role="user", parts=[part])
    if message.role is LLMRole.ASSISTANT:
        parts = [types.Part(text=message.text)] if message.text else []
        parts += [
            types.Part(
                function_call=types.FunctionCall(id=c.call_id, name=c.name, args=dict(c.args))
            )
            for c in message.tool_calls
        ]
        return types.Content(role="model", parts=parts)
    return types.Content(role="user", parts=[types.Part(text=message.text)])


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
        contents: Any = [_content(m) for m in request.messages]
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
                    calls = tuple(
                        ToolCall(c.id or f"call-{i}", c.name or "", dict(c.args or {}))
                        for i, c in enumerate(chunk.function_calls or [])
                    )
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


def _parts(chunk: Any) -> list[Any]:
    candidates = chunk.candidates or []
    if not candidates or candidates[0].content is None:
        return []
    return list(candidates[0].content.parts or [])
