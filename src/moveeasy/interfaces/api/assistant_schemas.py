"""Esquemas del asistente (spec 07a §6). Estrictos: un campo desconocido (`user_id`, un rol
`tool`, resultados de herramientas...) es un 422. Las reglas de negocio (longitudes, roles, rutas)
las valida `domain`; aquí solo se acota el tamaño para no parsear cuerpos desmesurados."""

import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from moveeasy.domain.assistant import (
    AssistantAnswerEvent,
    CitationEvent,
    DoneEvent,
    ErrorEvent,
    TokenEvent,
    ToolStatusEvent,
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ChatMessageIn(_Strict):
    role: str = Field(max_length=16)
    content: str = Field(max_length=20_000)


class ScreenContextIn(_Strict):
    route: str = Field(max_length=200)
    field_id: str | None = Field(default=None, max_length=100)
    move_id: str | None = Field(default=None, max_length=64)


class ChatRequest(_Strict):
    messages: list[ChatMessageIn] = Field(max_length=200)
    screen_context: ScreenContextIn


class FeedbackRequest(_Strict):
    message_id: str = Field(max_length=64)
    rating: str = Field(max_length=16)
    route: str = Field(max_length=200)


def sse_event(event: AssistantAnswerEvent) -> str:
    """Un evento SSE (`event:` + `data:` JSON en una línea). El JSON escapa los saltos de línea,
    así que ningún texto del modelo puede inyectar campos ni eventos."""
    name: str
    data: dict[str, Any]
    match event:
        case TokenEvent(text=text):
            name, data = "token", {"text": text}
        case CitationEvent(citation=c):
            name, data = (
                "citation",
                {
                    "document_id": c.document_id,
                    "title": c.title,
                    "source_ref": c.source_ref,
                },
            )
        case ToolStatusEvent(tool=tool, label=label, state=state):
            name, data = "tool_status", {"tool": tool, "label": label, "state": state.value}
        case DoneEvent(message_id=message_id, usage=usage):
            name, data = (
                "done",
                {
                    "message_id": str(message_id),
                    "usage": {
                        "input_tokens": usage.input_tokens,
                        "output_tokens": usage.output_tokens,
                    },
                },
            )
        case ErrorEvent(code=code, message=message):
            name, data = "error", {"code": code, "message": message}
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
