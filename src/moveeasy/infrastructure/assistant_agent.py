"""Agente del asistente con LangGraph (07a §5, 07b §7): recuperar → decidir → bucle de pasos con
herramientas → responder (o respuesta fija).

El grafo solo cablea piezas de `application` (recuperación, decisión RN-05, armado del prompt) y
emite los eventos del dominio como eventos *custom* del stream, de modo que el texto llega token a
token. No guarda estado entre peticiones (sin *checkpointer*: el historial lo aporta el cliente,
RN-03) y no activa ninguna telemetría de LangChain/LangSmith.
"""

import asyncio
import json
import logging
import os
import secrets
import time
from collections.abc import AsyncIterator, Mapping
from typing import Any, TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from langgraph.types import StreamWriter

from moveeasy.application.assistant.errors import AssistantUnavailableError, UnavailableReason
from moveeasy.application.assistant.llm import (
    LLMChunk,
    LLMClient,
    LLMMessage,
    LLMRequest,
    LLMRole,
    ToolCall,
)
from moveeasy.application.assistant.ports import AssistantAgent, AssistantRequest
from moveeasy.application.assistant.rag import (
    NO_RELIABLE_INFO_MESSAGE,
    ContextRetriever,
    RagDecision,
    build_llm_request,
    decide_answer,
)
from moveeasy.application.assistant.read_tools.envelope import wrap_result
from moveeasy.application.assistant.read_tools.labels import label_for
from moveeasy.application.assistant.tools import (
    ToolContext,
    ToolFailure,
    ToolFailureCode,
    ToolRegistry,
    ToolResult,
)
from moveeasy.domain.assistant import (
    AssistantAnswerEvent,
    Citation,
    CitationEvent,
    DoneEvent,
    KnowledgeChunk,
    TokenEvent,
    ToolState,
    ToolStatusEvent,
    Usage,
)

logger = logging.getLogger("moveeasy.assistant.agent")


_TRACING_VARIABLES = (
    "LANGSMITH_TRACING",
    "LANGCHAIN_TRACING_V2",
    "LANGCHAIN_TRACING",
    "LANGSMITH_TRACING_V2",
)


class TelemetryEnabledError(Exception):
    """Hay telemetría remota de LangChain/LangSmith activa: enviaría los mensajes del usuario (y
    los fragmentos del prompt) a un tercero. El mensaje nombra la variable, nunca su valor."""


def ensure_no_remote_tracing(environ: Mapping[str, str] | None = None) -> None:
    """LangGraph/LangChain pueden enviar trazas a LangSmith con solo definir una variable de
    entorno (p. ej. en el equipo de quien ejecuta un comando). El asistente se niega a arrancar así
    (A02/A09, LLM02): el contenido de las conversaciones no sale a ningún servicio de trazas."""
    env = os.environ if environ is None else environ
    for name in _TRACING_VARIABLES:
        if env.get(name, "").strip().lower() in {"1", "true", "yes", "on"}:
            raise TelemetryEnabledError(
                f"{name} está activa: desactívala, las conversaciones no salen a LangSmith"
            )


DEFAULT_MAX_STEPS = 4
DEFAULT_MAX_TOOL_CALLS = 6
DEFAULT_TOOL_TIMEOUT_S = 5.0
STEP_SEPARATOR = "\n\n"

# Se añade al prompt del paso final (sin herramientas) cuando el bucle se corta (07b RA-02, RA-03)
LIMIT_HINT = (
    "LÍMITE ALCANZADO: no puedes consultar más datos del usuario. Responde AHORA con lo que ya "
    "tienes e indica brevemente que la respuesta puede estar incompleta. No inventes cifras."
)
FAILED_TOOL_MESSAGES = {
    "unknown": "Herramienta desconocida: no está disponible.",
    "limit": "Se alcanzó el límite de consultas de este mensaje.",
    "loop": "Ya hiciste exactamente esta consulta: no se repite.",
    "timeout": "La consulta tardó demasiado.",
    "error": "Ahora mismo no puedo consultar tus datos.",
}


class _State(TypedDict, total=False):
    request: AssistantRequest
    chunks: list[KnowledgeChunk]
    system: str
    messages: list[LLMMessage]
    boundary: str  # marca aleatoria por petición que delimita los resultados de herramienta
    deadline: float  # `loop.time()` límite de TODA la petición (RN-19, RA-04)
    steps: int
    tool_calls: int
    last_signature: str | None
    stop_reason: str | None  # "tool_limit" | "loop": el siguiente paso responde sin herramientas
    usage: Usage
    emitted: bool


def _failure(kind: str, code: ToolFailureCode) -> ToolFailure:
    return ToolFailure(code, FAILED_TOOL_MESSAGES[kind])


def _signature(call: ToolCall) -> str:
    return f"{call.name}:{json.dumps(call.args, sort_keys=True, default=str)}"


class LangGraphAssistantAgent(AssistantAgent):
    def __init__(
        self,
        llm: LLMClient,
        retriever: ContextRetriever,
        tools: ToolRegistry,
        *,
        system_prompt: str,
        max_output_tokens: int,
        request_timeout_s: float,
        max_steps: int = DEFAULT_MAX_STEPS,
        max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
        tool_timeout_s: float = DEFAULT_TOOL_TIMEOUT_S,
    ) -> None:
        ensure_no_remote_tracing()
        self._llm, self._retriever, self._tools = llm, retriever, tools
        self._system_prompt, self._max_tokens = system_prompt, max_output_tokens
        self._timeout = request_timeout_s
        self._max_steps, self._max_tool_calls = max_steps, max_tool_calls
        self._tool_timeout = tool_timeout_s
        self._graph = self._build()

    def _build(self) -> Any:
        graph = StateGraph(_State)
        graph.add_node("retrieve", self._retrieve)
        graph.add_node("prepare", self._prepare)
        graph.add_node("agent", self._agent)
        graph.add_node("tools", self._run_tools)
        graph.add_node("finish", self._finish)
        graph.add_node("fixed", self._fixed)
        graph.add_edge(START, "retrieve")
        graph.add_conditional_edges(
            "retrieve", self._route, {"prepare": "prepare", "fixed": "fixed"}
        )
        graph.add_edge("prepare", "agent")
        graph.add_conditional_edges(
            "agent", self._after_agent, {"tools": "tools", "finish": "finish"}
        )
        graph.add_edge("tools", "agent")
        graph.add_edge("finish", END)
        graph.add_edge("fixed", END)
        return graph.compile()

    async def stream_answer(self, request: AssistantRequest) -> AsyncIterator[AssistantAnswerEvent]:
        # Cada paso del bucle son dos nodos (agent + tools): el límite por defecto de LangGraph (25)
        # se queda corto con `max_steps` altos
        config = {"recursion_limit": 2 * self._max_steps + 12}
        stream = self._graph.astream({"request": request}, config, stream_mode="custom")
        try:
            async for event in stream:
                yield event
        finally:
            await stream.aclose()  # cancelar la generación si el cliente se desconecta

    # --- recuperar y decidir -------------------------------------------------------------------

    async def _retrieve(self, state: _State) -> _State:
        deadline = asyncio.get_running_loop().time() + self._timeout
        chunks = await self._retriever.retrieve(
            state["request"].conversation.last_user_message.content
        )
        return {"chunks": chunks, "deadline": deadline}

    def _route(self, state: _State) -> str:
        decision = decide_answer(
            state["chunks"],
            state["request"].field_help,
            tools_available=not self._tools.is_empty(),
        )
        logger.info(
            "assistant_rag request_id=%s chunks=%d decision=%s",
            state["request"].request_id,
            len(state["chunks"]),
            decision.value,
        )
        return "prepare" if decision is RagDecision.ANSWER_WITH_LLM else "fixed"

    async def _fixed(self, state: _State, writer: StreamWriter) -> _State:
        writer(TokenEvent(NO_RELIABLE_INFO_MESSAGE))
        writer(DoneEvent(uuid4()))
        return {}

    async def _prepare(self, state: _State) -> _State:
        base = build_llm_request(
            self._system_prompt,
            state["request"],
            state["chunks"],
            max_output_tokens=self._max_tokens,
        )
        return {
            "system": base.system_prompt,
            "messages": list(base.messages),
            "boundary": secrets.token_hex(6),
            "steps": 0,
            "tool_calls": 0,
            "last_signature": None,
            "stop_reason": None,
            "usage": Usage(),
            "emitted": False,
        }

    # --- un paso del bucle: una llamada al modelo ----------------------------------------------

    async def _agent(self, state: _State, writer: StreamWriter) -> _State:
        steps = state["steps"] + 1
        stop_reason = state["stop_reason"]
        # El ÚLTIMO paso permitido nunca lleva herramientas: así el bucle siempre termina en texto
        tools_allowed = (
            stop_reason is None and steps < self._max_steps and not self._tools.is_empty()
        )
        system = state["system"]
        if stop_reason is not None or (steps == self._max_steps and steps > 1):
            system = f"{system}\n\n{LIMIT_HINT}"
        request = LLMRequest(
            system,
            tuple(state["messages"]),
            self._max_tokens,
            self._tools.specs() if tools_allowed else (),
        )
        text_parts: list[str] = []
        calls: list[ToolCall] = []
        usage = state["usage"]
        emitted = state["emitted"]
        try:
            async with asyncio.timeout_at(state["deadline"]):
                async for chunk in self._llm.stream(request):
                    emitted = self._consume(chunk, text_parts, calls, writer, emitted)
                    if chunk.usage is not None:
                        usage = usage + chunk.usage
        except TimeoutError:
            raise AssistantUnavailableError(UnavailableReason.TIMEOUT) from None
        pending = tuple(calls) if tools_allowed else ()  # sin herramientas no puede haber llamadas
        message = LLMMessage(LLMRole.ASSISTANT, "".join(text_parts), pending)
        return {
            "steps": steps,
            "usage": usage,
            "emitted": emitted,
            "messages": [*state["messages"], message],
        }

    @staticmethod
    def _consume(
        chunk: LLMChunk,
        text_parts: list[str],
        calls: list[ToolCall],
        writer: StreamWriter,
        emitted: bool,
    ) -> bool:
        if chunk.text:
            if emitted and not text_parts:  # separa el texto de este paso del de los anteriores
                writer(TokenEvent(STEP_SEPARATOR))
            text_parts.append(chunk.text)
            writer(TokenEvent(chunk.text))
            emitted = True
        calls.extend(chunk.tool_calls)
        return emitted

    @staticmethod
    def _after_agent(state: _State) -> str:
        return "tools" if state["messages"][-1].tool_calls else "finish"

    # --- ejecución de herramientas -------------------------------------------------------------

    async def _run_tools(self, state: _State, writer: StreamWriter) -> _State:
        request = state["request"]
        context = ToolContext(
            request.user_id, request.request_id, default_move_id=request.default_move_id
        )
        made, last_signature = state["tool_calls"], state["last_signature"]
        stop_reason = state["stop_reason"]
        replies: list[LLMMessage] = []
        for call in state["messages"][-1].tool_calls:
            signature = _signature(call)
            if made >= self._max_tool_calls:  # RA-02
                result: ToolResult = _failure("limit", ToolFailureCode.UNAVAILABLE)
                stop_reason = stop_reason or "tool_limit"
                self._emit_status(call.name, ToolState.FAILED, writer)
            elif signature == last_signature:  # RA-03: misma herramienta y mismos argumentos
                result = _failure("loop", ToolFailureCode.INVALID_ARGS)
                stop_reason = stop_reason or "loop"
                self._emit_status(call.name, ToolState.FAILED, writer)
            else:
                result = await self._execute(call, context, state["deadline"], writer)
            made += 1
            last_signature = signature
            replies.append(
                LLMMessage(
                    LLMRole.TOOL,
                    wrap_result(call.name, result, state["boundary"]),
                    tool_call_id=call.call_id,
                    tool_name=call.name,
                )
            )
        return {
            "messages": [*state["messages"], *replies],
            "tool_calls": made,
            "last_signature": last_signature,
            "stop_reason": stop_reason,
        }

    async def _execute(
        self, call: ToolCall, context: ToolContext, deadline: float, writer: StreamWriter
    ) -> ToolResult:
        tool = self._tools.get(call.name)
        if tool is None:  # RA-06: el registro es cerrado; un nombre inventado es un paso perdido
            return _failure("unknown", ToolFailureCode.INVALID_ARGS)
        self._emit_status(call.name, ToolState.RUNNING, writer)
        loop = asyncio.get_running_loop()
        started = time.monotonic()
        outcome = "ok"
        try:
            async with asyncio.timeout_at(min(loop.time() + self._tool_timeout, deadline)):
                result = await tool.execute(context, call.args)
            if isinstance(result, ToolFailure):
                outcome = result.code.value
        except TimeoutError:
            if loop.time() >= deadline:  # se agotó la petición entera, no solo la herramienta
                raise AssistantUnavailableError(UnavailableReason.TIMEOUT) from None
            result, outcome = _failure("timeout", ToolFailureCode.UNAVAILABLE), "timeout"
        except Exception as exc:  # una herramienta rota no tumba el chat
            result, outcome = _failure("error", ToolFailureCode.UNAVAILABLE), type(exc).__name__
        # A09: nunca argumentos ni datos devueltos
        logger.info(
            "assistant_tool request_id=%s user_id=%s tool=%s duration_ms=%d result=%s",
            context.request_id,
            context.user_id,
            call.name,
            int((time.monotonic() - started) * 1000),
            outcome,
        )
        failed = isinstance(result, ToolFailure)
        self._emit_status(call.name, ToolState.FAILED if failed else ToolState.DONE, writer)
        return result

    @staticmethod
    def _emit_status(tool: str, state: ToolState, writer: StreamWriter) -> None:
        label = label_for(tool, state)  # etiqueta FIJA (AC-09); sin etiqueta no hay evento
        if label is not None:
            writer(ToolStatusEvent(tool, label, state))

    # --- cierre --------------------------------------------------------------------------------

    async def _finish(self, state: _State, writer: StreamWriter) -> _State:
        if not state["emitted"]:  # bloqueada por seguridad, vacía o sin texto: no es una respuesta
            raise AssistantUnavailableError(UnavailableReason.PROVIDER_DOWN)
        seen: set[str] = set()
        for found in state["chunks"]:  # RN-06: cita las fuentes usadas, una vez por documento
            if found.document_id not in seen:
                seen.add(found.document_id)
                writer(CitationEvent(Citation.of(found)))
        writer(DoneEvent(uuid4(), state["usage"]))
        return {}
