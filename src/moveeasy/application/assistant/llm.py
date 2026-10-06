"""Puerto del LLM de generación (spec 07a §5). Sin dependencias del SDK de Gemini: la traducción
(incluida la de function-calling de la 07b) vive en `infrastructure`."""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from moveeasy.application.assistant.tools import ToolSpec
from moveeasy.domain.assistant import Usage


class LLMRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"  # resultado de herramienta (07b): dato no confiable


@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    args: Mapping[str, Any]


@dataclass(frozen=True)
class LLMMessage:
    role: LLMRole
    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    tool_name: str | None = None


@dataclass(frozen=True)
class LLMRequest:
    system_prompt: str
    messages: tuple[LLMMessage, ...]
    max_output_tokens: int
    tools: tuple[ToolSpec, ...] = ()


@dataclass(frozen=True)
class LLMChunk:
    """Fragmento de la respuesta en *streaming*: texto, llamadas a herramienta y/o uso final."""

    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    usage: Usage | None = None


class LLMClient(ABC):
    @abstractmethod
    def stream(self, request: LLMRequest) -> AsyncIterator[LLMChunk]:
        """Genera la respuesta por fragmentos. Los errores del proveedor (límite, caída, timeout)
        se lanzan como `AssistantUnavailableError`; nunca el error en bruto."""
