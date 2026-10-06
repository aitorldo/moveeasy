"""Asistente de chat (spec 07a §6): `POST /assistant/chat` (SSE) y `POST /assistant/feedback`."""

import logging
import re
from collections.abc import AsyncIterator
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import StreamingResponse

from moveeasy.application.assistant.ask_assistant import AskAssistantCommand
from moveeasy.application.assistant.errors import (
    AssistantCapacityReachedError,
    AssistantQuotaExceededError,
    AssistantUnavailableError,
)
from moveeasy.application.assistant.feedback import SubmitAssistantFeedback
from moveeasy.domain.assistant import AssistantAnswerEvent, ErrorEvent
from moveeasy.interfaces.api.assistant_schemas import (
    ChatRequest,
    FeedbackRequest,
    sse_event,
)
from moveeasy.interfaces.api.dependencies import (
    CurrentUserId,
    enforce_assistant_user_limit,
    enforce_write_user_limit,
    get_assistant_factory,
    get_current_user_id,
    get_submit_assistant_feedback,
)
from moveeasy.interfaces.api.errors import ASSISTANT_UNAVAILABLE
from moveeasy.interfaces.api.schemas import ErrorResponse
from moveeasy.interfaces.assistant_wiring import AssistantFactory

logger = logging.getLogger("moveeasy.api")
_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")

# Privado por defecto (spec 03, RN-7): la autenticación se resuelve ANTES que el cuerpo
router = APIRouter(
    prefix="/api/v1/assistant", tags=["assistant"], dependencies=[Depends(get_current_user_id)]
)

_ERRORS: dict[int | str, dict[str, Any]] = {
    code: {"model": ErrorResponse, "description": text}
    for code, text in {
        401: "UNAUTHORIZED",
        403: "ASSISTANT_NOT_ENABLED",
        413: "PAYLOAD_TOO_LARGE",
        422: "VALIDATION_ERROR",
        429: "ASSISTANT_RATE_LIMITED, QUOTA_EXCEEDED o ASSISTANT_CAPACITY_REACHED",
        503: "ASSISTANT_UNAVAILABLE",
    }.items()
}
_SSE_HEADERS = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
_STREAM_ERRORS = (
    AssistantUnavailableError,
    AssistantQuotaExceededError,
    AssistantCapacityReachedError,
)


async def _stream(
    first: AssistantAnswerEvent, events: AsyncIterator[AssistantAnswerEvent]
) -> AsyncIterator[str]:
    """Emite el evento ya cebado y el resto. Un fallo tras iniciar el stream (HTTP ya 200) sale
    como evento `error` con mensaje genérico. Al cerrarse (el cliente se desconecta) cancela la
    generación: `aclose` propaga la cancelación al agente y al proveedor."""
    try:
        yield sse_event(first)
        async for event in events:
            yield sse_event(event)
    except _STREAM_ERRORS as exc:
        logger.warning("assistant_stream_error type=%s", type(exc).__name__)
        yield sse_event(ErrorEvent(*ASSISTANT_UNAVAILABLE))
    except Exception:
        logger.error("assistant_stream_failed", exc_info=True)
        yield sse_event(ErrorEvent("INTERNAL_ERROR", "Error interno del servidor."))
    finally:
        await events.aclose()  # type: ignore[attr-defined]


def _request_id(request: Request) -> str:
    """Correlación de logs: el `X-Request-Id` del cliente solo se acepta si es inocuo (evita
    falsificar o inyectar líneas en el log); si no, uno nuevo."""
    given = request.headers.get("x-request-id", "")
    return given if _REQUEST_ID.fullmatch(given) else uuid4().hex


@router.post(
    "/chat",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}, **_ERRORS},
    dependencies=[Depends(enforce_assistant_user_limit)],  # RN-17, antes de leer el cuerpo
)
async def chat(
    body: ChatRequest,
    user_id: CurrentUserId,
    request: Request,
    factory: Annotated[AssistantFactory, Depends(get_assistant_factory)],
) -> StreamingResponse:
    ask = factory.for_user(user_id)  # 403 si está deshabilitado
    events = ask.execute(
        AskAssistantCommand(
            user_id=user_id,
            request_id=_request_id(request),
            messages=[(m.role, m.content) for m in body.messages],
            route=body.screen_context.route,
            field_id=body.screen_context.field_id,
            move_id=body.screen_context.move_id,
        )
    )
    try:
        first = await anext(events)  # CEBADO: validación, cuota y proveedor salen como HTTP real
    except StopAsyncIteration:
        return StreamingResponse(iter(()), media_type="text/event-stream", headers=_SSE_HEADERS)
    return StreamingResponse(
        _stream(first, events), media_type="text/event-stream", headers=_SSE_HEADERS
    )


@router.post(
    "/feedback",
    status_code=204,
    responses=_ERRORS,
    dependencies=[Depends(enforce_write_user_limit)],
)
async def feedback(
    body: FeedbackRequest,
    user_id: CurrentUserId,
    use_case: Annotated[SubmitAssistantFeedback, Depends(get_submit_assistant_feedback)],
) -> Response:
    await use_case.execute(user_id, body.message_id, body.rating, body.route)
    return Response(status_code=204)
