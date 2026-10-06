"""Caso de uso `AskAssistant` (spec 07a §5): valida, resuelve el contexto de pantalla y delega en
el agente. No conoce LangGraph, Gemini ni la BD vectorial, y NO cambia al registrar herramientas
(07b): lo único que mira del registro es si está vacío."""

import logging
import time
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from uuid import UUID

from moveeasy.application.assistant.ports import AssistantAgent, AssistantRequest, FieldHelpCatalog
from moveeasy.application.assistant.tools import ToolRegistry
from moveeasy.application.ports import MoveRepository
from moveeasy.domain.assistant import (
    AssistantAnswerEvent,
    ChatMessage,
    CitationEvent,
    Conversation,
    DoneEvent,
    ScreenContext,
    TokenEvent,
    Usage,
)

logger = logging.getLogger("moveeasy.assistant")


@dataclass(frozen=True)
class AssistantLimits:
    max_message_chars: int
    max_history_messages: int


@dataclass(frozen=True)
class AskAssistantCommand:
    """Entrada cruda del endpoint. El cliente nunca aporta `user_id` (viene de la sesión)."""

    user_id: UUID
    request_id: str
    messages: Sequence[tuple[str, str]]  # (rol, contenido)
    route: str
    field_id: str | None = None
    move_id: str | None = None


class AskAssistant:
    def __init__(
        self,
        agent: AssistantAgent,
        catalog: FieldHelpCatalog,
        tools: ToolRegistry,
        moves: MoveRepository,
        limits: AssistantLimits,
    ) -> None:
        self._agent, self._catalog, self._tools = agent, catalog, tools
        self._moves, self._limits = moves, limits

    async def execute(self, command: AskAssistantCommand) -> AsyncIterator[AssistantAnswerEvent]:
        """Generador asíncrono: la validación y el primer evento ocurren en el primer `anext`, de
        modo que el endpoint puede *cebar* el stream y devolver un HTTP real si algo falla."""
        request = await self._prepare(command)
        started = time.monotonic()
        tokens = citations = 0
        usage = Usage()
        outcome = "ok"
        try:
            async for event in self._agent.stream_answer(request):
                if isinstance(event, TokenEvent):
                    tokens += 1
                elif isinstance(event, CitationEvent):
                    citations += 1
                elif isinstance(event, DoneEvent):
                    usage = event.usage
                yield event
        except BaseException as exc:
            outcome = type(exc).__name__  # solo el tipo: nunca el mensaje ni el contenido
            raise
        finally:
            # «Registra consumo al terminar» (RN-20): tokens al log; nunca el texto (A09)
            logger.info(
                "assistant_answer request_id=%s user_id=%s latency_ms=%d citations=%d "
                "input_tokens=%d output_tokens=%d result=%s",
                command.request_id,
                command.user_id,
                int((time.monotonic() - started) * 1000),
                citations,
                usage.input_tokens,
                usage.output_tokens,
                outcome,
            )

    async def _prepare(self, command: AskAssistantCommand) -> AssistantRequest:
        limits = self._limits
        messages = [
            ChatMessage.create(role, content, max_chars=limits.max_message_chars)
            for role, content in command.messages
        ]
        conversation = Conversation.create(messages, max_messages=limits.max_history_messages)
        screen = ScreenContext.create(
            command.route,
            command.field_id,
            command.move_id,
            known_routes=self._catalog.known_routes(),
        )
        field_help = self._catalog.get(screen.route, screen.field_id) if screen.field_id else None
        route_help = () if field_help else self._catalog.list_for_route(screen.route)
        return AssistantRequest(
            conversation=conversation,
            screen=screen,
            user_id=command.user_id,
            request_id=command.request_id,
            field_help=field_help,
            route_help=route_help,
            default_move_id=await self._owned_move(command.user_id, screen),
        )

    async def _owned_move(self, user_id: UUID, screen: ScreenContext) -> UUID | None:
        """07b-D7: el servidor valida que la mudanza de la pantalla es del usuario. Solo se consulta
        si hay herramientas (con el registro vacío, sin acceso a BD). Si no es suya, se ignora en
        silencio: no se distingue de una inexistente (anti-enumeración)."""
        if self._tools.is_empty() or screen.move_id is None:
            return None
        move = await self._moves.get(user_id, screen.move_id)
        return move.id if move is not None else None
