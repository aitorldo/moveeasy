"""Agente del asistente con LangGraph (spec 07a §5): recuperar → decidir → generar | respuesta fija.

El grafo solo cablea piezas de `application` (recuperación, decisión RN-05, armado del prompt) y
emite los eventos del dominio como eventos *custom* del stream, de modo que el texto llega token a
token. No guarda estado entre peticiones (sin *checkpointer*: el historial lo aporta el cliente,
RN-03) y no activa ninguna telemetría de LangChain/LangSmith.
"""

import asyncio
import logging
import os
from collections.abc import AsyncIterator, Mapping
from typing import Any, TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph
from langgraph.types import StreamWriter

from moveeasy.application.assistant.errors import AssistantUnavailableError, UnavailableReason
from moveeasy.application.assistant.llm import LLMClient
from moveeasy.application.assistant.ports import AssistantAgent, AssistantRequest
from moveeasy.application.assistant.rag import (
    NO_RELIABLE_INFO_MESSAGE,
    ContextRetriever,
    RagDecision,
    build_llm_request,
    decide_answer,
)
from moveeasy.application.assistant.tools import ToolRegistry
from moveeasy.domain.assistant import (
    AssistantAnswerEvent,
    Citation,
    CitationEvent,
    DoneEvent,
    KnowledgeChunk,
    TokenEvent,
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


class _State(TypedDict, total=False):
    request: AssistantRequest
    chunks: list[KnowledgeChunk]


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
    ) -> None:
        ensure_no_remote_tracing()
        self._llm, self._retriever, self._tools = llm, retriever, tools
        self._system_prompt, self._max_tokens = system_prompt, max_output_tokens
        self._timeout = request_timeout_s
        self._graph = self._build()

    def _build(self) -> Any:
        graph = StateGraph(_State)
        graph.add_node("retrieve", self._retrieve)
        graph.add_node("generate", self._generate)
        graph.add_node("fixed", self._fixed)
        graph.add_edge(START, "retrieve")
        graph.add_conditional_edges(
            "retrieve", self._route, {"generate": "generate", "fixed": "fixed"}
        )
        graph.add_edge("generate", END)
        graph.add_edge("fixed", END)
        return graph.compile()

    async def stream_answer(self, request: AssistantRequest) -> AsyncIterator[AssistantAnswerEvent]:
        stream = self._graph.astream({"request": request}, stream_mode="custom")
        try:
            async for event in stream:
                yield event
        finally:
            await stream.aclose()  # cancelar la generación si el cliente se desconecta

    # --- nodos ---------------------------------------------------------------------------------

    async def _retrieve(self, state: _State) -> _State:
        chunks = await self._retriever.retrieve(
            state["request"].conversation.last_user_message.content
        )
        return {"chunks": chunks}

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
        return "generate" if decision is RagDecision.ANSWER_WITH_LLM else "fixed"

    async def _fixed(self, state: _State, writer: StreamWriter) -> _State:
        writer(TokenEvent(NO_RELIABLE_INFO_MESSAGE))
        writer(DoneEvent(uuid4()))
        return {}

    async def _generate(self, state: _State, writer: StreamWriter) -> _State:
        request, chunks = state["request"], state["chunks"]
        llm_request = build_llm_request(
            self._system_prompt,
            request,
            chunks,
            max_output_tokens=self._max_tokens,
            tools=self._tools.specs(),
        )
        usage = Usage()
        emitted = False
        try:
            async with asyncio.timeout(self._timeout):
                async for chunk in self._llm.stream(llm_request):
                    if chunk.text:
                        emitted = True
                        writer(TokenEvent(chunk.text))
                    if chunk.usage is not None:
                        usage = chunk.usage
        except TimeoutError:
            raise AssistantUnavailableError(UnavailableReason.TIMEOUT) from None
        if not emitted:  # bloqueada por seguridad, vacía o sin texto: no es una respuesta
            raise AssistantUnavailableError(UnavailableReason.PROVIDER_DOWN)
        seen: set[str] = set()
        for found in chunks:  # RN-06: cita las fuentes usadas, una vez por documento
            if found.document_id not in seen:
                seen.add(found.document_id)
                writer(CitationEvent(Citation.of(found)))
        writer(DoneEvent(uuid4(), usage))
        return {}
