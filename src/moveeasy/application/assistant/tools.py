"""Herramientas del asistente (spec 07a §5, 07b §5). En la 07a el registro está VACÍO; los tipos
se definen ya aquí para que la 07b solo registre herramientas, sin tocar puertos (AC-11)."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class ToolSpec:
    """Nombre, descripción para el LLM y `input_schema` (JSON Schema como `dict`). Nunca contiene
    `user_id`: la identidad la pone siempre el servidor (07b-D2)."""

    name: str
    description: str
    input_schema: Mapping[str, Any]


@dataclass(frozen=True)
class ToolContext:
    """Contexto de una ejecución, construido por `AskAssistant` desde la sesión. Inmutable."""

    user_id: UUID
    request_id: str
    locale: str = "es"
    # Mudanza que el usuario está viendo, YA validada como propiedad suya (07b-D7), o None
    default_move_id: UUID | None = None


class ToolFailureCode(StrEnum):
    NOT_FOUND = "not_found"  # inexistente O ajeno: indistinguible (anti-IDOR)
    INVALID_ARGS = "invalid_args"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class ToolSuccess:
    data: Mapping[str, Any]
    truncated: bool = False
    total: int | None = None


@dataclass(frozen=True)
class ToolFailure:
    code: ToolFailureCode
    user_message: str


ToolResult = ToolSuccess | ToolFailure


class AssistantTool(ABC):
    @property
    @abstractmethod
    def spec(self) -> ToolSpec: ...

    @abstractmethod
    async def execute(self, context: ToolContext, args: Mapping[str, Any]) -> ToolResult:
        """Solo lectura. Con argumentos inválidos devuelve `ToolFailure`, no lanza."""


class ToolRegistry:
    """Registro cerrado de herramientas: el LLM no puede invocar nada que no esté aquí."""

    def __init__(self) -> None:
        self._tools: dict[str, AssistantTool] = {}

    def register(self, tool: AssistantTool) -> None:
        name = tool.spec.name
        if name in self._tools:
            raise ValueError(f"herramienta duplicada: {name}")
        self._tools[name] = tool

    def get(self, name: str) -> AssistantTool | None:
        return self._tools.get(name)

    def specs(self) -> tuple[ToolSpec, ...]:
        return tuple(self._tools[name].spec for name in sorted(self._tools))

    def is_empty(self) -> bool:
        return not self._tools
