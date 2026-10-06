"""Asistente de chat (spec 07a §4): value objects y reglas de validación, en Python puro.

Los límites (longitud, número de turnos, rutas conocidas) llegan como parámetros desde la
configuración y el catálogo de ayudas: el dominio no los conoce ni importa nada externo. Ningún
error incluye el texto del usuario (puede contener datos personales).
"""

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from moveeasy.domain.exceptions import DomainError


class ChatRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class AssistantInputReason(StrEnum):
    EMPTY_MESSAGE = "EMPTY_MESSAGE"
    MESSAGE_TOO_LONG = "MESSAGE_TOO_LONG"
    EMPTY_CONVERSATION = "EMPTY_CONVERSATION"
    TOO_MANY_MESSAGES = "TOO_MANY_MESSAGES"
    INVALID_ROLE = "INVALID_ROLE"
    LAST_MESSAGE_NOT_USER = "LAST_MESSAGE_NOT_USER"
    CONSECUTIVE_ASSISTANT_MESSAGES = "CONSECUTIVE_ASSISTANT_MESSAGES"
    INVALID_ROUTE = "INVALID_ROUTE"
    UNKNOWN_ROUTE = "UNKNOWN_ROUTE"
    INVALID_FIELD_ID = "INVALID_FIELD_ID"
    UNKNOWN_FIELD = "UNKNOWN_FIELD"
    INVALID_MOVE_ID = "INVALID_MOVE_ID"
    INVALID_RATING = "INVALID_RATING"
    INVALID_MESSAGE_ID = "INVALID_MESSAGE_ID"


class InvalidAssistantInputError(DomainError, ValueError):
    """La entrada del chat incumple una regla. Solo lleva el motivo, nunca el contenido."""

    def __init__(self, reason: AssistantInputReason) -> None:
        self.reason = reason
        super().__init__(f"Entrada del asistente no válida: {reason.name}")


# Se permiten salto de línea y tabulador; cualquier otro carácter de control se elimina.
_KEPT_CONTROLS = {"\n", "\t"}


def _clean(text: str) -> str:
    return "".join(
        ch for ch in text if ch in _KEPT_CONTROLS or unicodedata.category(ch) != "Cc"
    ).strip()


def _has_visible_text(text: str) -> bool:
    """Falso con solo espacios, controles o caracteres de formato invisibles (p. ej. U+200B)."""
    return any(not ch.isspace() and unicodedata.category(ch) not in ("Cc", "Cf") for ch in text)


@dataclass(frozen=True)
class ChatMessage:
    role: ChatRole
    content: str

    @classmethod
    def create(cls, role: str, content: str, *, max_chars: int) -> "ChatMessage":
        """RN-01 y RN-03: solo `user` y `assistant` (nunca `system` ni `tool`); contenido de 1 a
        `max_chars` caracteres tras quitar controles y espacios en los extremos."""
        try:
            parsed = ChatRole(role)
        except ValueError:
            raise InvalidAssistantInputError(AssistantInputReason.INVALID_ROLE) from None
        cleaned = _clean(content)
        if not _has_visible_text(cleaned):
            raise InvalidAssistantInputError(AssistantInputReason.EMPTY_MESSAGE)
        if len(cleaned) > max_chars:
            raise InvalidAssistantInputError(AssistantInputReason.MESSAGE_TOO_LONG)
        return cls(parsed, cleaned)


@dataclass(frozen=True)
class Conversation:
    """Historial del cliente (no confiable, RN-03); termina en un mensaje del usuario."""

    messages: tuple[ChatMessage, ...]

    @classmethod
    def create(cls, messages: Sequence[ChatMessage], *, max_messages: int) -> "Conversation":
        if not messages:
            raise InvalidAssistantInputError(AssistantInputReason.EMPTY_CONVERSATION)
        if len(messages) > max_messages:  # RN-02: no se trunca en silencio
            raise InvalidAssistantInputError(AssistantInputReason.TOO_MANY_MESSAGES)
        if messages[-1].role is not ChatRole.USER:
            raise InvalidAssistantInputError(AssistantInputReason.LAST_MESSAGE_NOT_USER)
        if (
            len(messages) >= 3
            and messages[-2].role is ChatRole.ASSISTANT
            and messages[-3].role is ChatRole.ASSISTANT
        ):
            raise InvalidAssistantInputError(AssistantInputReason.CONSECUTIVE_ASSISTANT_MESSAGES)
        return cls(tuple(messages))

    @property
    def last_user_message(self) -> ChatMessage:
        return self.messages[-1]

    @property
    def history(self) -> tuple[ChatMessage, ...]:
        """Todo menos el último mensaje del usuario."""
        return self.messages[:-1]


# Plantillas de ruta del frontend (`/moves/[id]/rooms/[roomId]`) e identificadores de campo
_ROUTE = re.compile(r"/(?:[A-Za-z0-9\[\]-]+(?:/[A-Za-z0-9\[\]-]+)*)?")
_FIELD_ID = re.compile(r"[a-z][a-z0-9_]{0,63}")
MAX_ROUTE_LENGTH = 120


@dataclass(frozen=True)
class ScreenContext:
    """Dónde está el usuario: plantilla de ruta, campo enfocado y mudanza que está viendo.

    `move_id` solo es un dato de pantalla: el servidor comprueba que pertenece al usuario antes de
    usarlo (07b) y el LLM nunca lo decide (D7 de la 07b).
    """

    route: str
    field_id: str | None = None
    move_id: UUID | None = None

    @classmethod
    def create(
        cls,
        route: str,
        field_id: str | None,
        move_id: str | None,
        *,
        known_routes: Mapping[str, frozenset[str]],
    ) -> "ScreenContext":
        """RN-08: la ruta debe estar en el catálogo y, si hay `field_id`, existir para esa ruta."""
        if len(route) > MAX_ROUTE_LENGTH or not _ROUTE.fullmatch(route):
            raise InvalidAssistantInputError(AssistantInputReason.INVALID_ROUTE)
        if route not in known_routes:
            raise InvalidAssistantInputError(AssistantInputReason.UNKNOWN_ROUTE)
        if field_id is not None:
            if not _FIELD_ID.fullmatch(field_id):
                raise InvalidAssistantInputError(AssistantInputReason.INVALID_FIELD_ID)
            if field_id not in known_routes[route]:
                raise InvalidAssistantInputError(AssistantInputReason.UNKNOWN_FIELD)
        parsed_move: UUID | None = None
        if move_id is not None:
            try:
                parsed_move = UUID(move_id)
            except (ValueError, AttributeError):
                raise InvalidAssistantInputError(AssistantInputReason.INVALID_MOVE_ID) from None
        return cls(route, field_id, parsed_move)


@dataclass(frozen=True)
class FieldHelp:
    """Ayuda de un campo del formulario (contenido de producto, RN-07)."""

    field_id: str
    route: str
    label: str
    description: str
    examples: tuple[str, ...] = ()
    common_mistakes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("field_id", "route", "label", "description"):
            if not getattr(self, name).strip():
                raise ValueError(f"FieldHelp.{name} no puede estar vacío")


@dataclass(frozen=True)
class KnowledgeChunk:
    """Fragmento de documentación recuperado. `score` es la similitud coseno (0 a 1)."""

    chunk_id: str
    document_id: str
    title: str
    text: str
    source_ref: str
    section: str = ""
    score: float = 0.0


@dataclass(frozen=True)
class Citation:
    """Fuente citada: nunca incluye el texto completo del fragmento (RN-06)."""

    document_id: str
    title: str
    source_ref: str

    @classmethod
    def of(cls, chunk: KnowledgeChunk) -> "Citation":
        return cls(chunk.document_id, chunk.title, chunk.source_ref)


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.input_tokens + other.input_tokens, self.output_tokens + other.output_tokens
        )


class ToolState(StrEnum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


@dataclass(frozen=True)
class TokenEvent:
    text: str


@dataclass(frozen=True)
class CitationEvent:
    citation: Citation


@dataclass(frozen=True)
class ToolStatusEvent:
    """Definido ya en la 07a (D-A13) para no tocar los puertos al añadir herramientas (07b):
    `label` sale de un mapa fijo, nunca del LLM; jamás lleva argumentos ni resultados."""

    tool: str
    label: str
    state: ToolState


@dataclass(frozen=True)
class DoneEvent:
    message_id: UUID
    usage: Usage = field(default_factory=Usage)


@dataclass(frozen=True)
class ErrorEvent:
    code: str
    message: str


AssistantAnswerEvent = TokenEvent | CitationEvent | ToolStatusEvent | DoneEvent | ErrorEvent


class FeedbackRating(StrEnum):
    UP = "up"
    DOWN = "down"


@dataclass(frozen=True)
class AssistantFeedback:
    """Solo metadatos (D8): nunca el contenido del mensaje ni texto libre."""

    user_id: UUID
    message_id: UUID
    rating: FeedbackRating
    route: str
    created_at: datetime

    @classmethod
    def create(
        cls,
        user_id: UUID,
        message_id: str,
        rating: str,
        route: str,
        created_at: datetime,
        *,
        known_routes: Mapping[str, frozenset[str]],
    ) -> "AssistantFeedback":
        try:
            parsed_id = UUID(message_id)
        except (ValueError, AttributeError):
            raise InvalidAssistantInputError(AssistantInputReason.INVALID_MESSAGE_ID) from None
        try:
            parsed_rating = FeedbackRating(rating)
        except ValueError:
            raise InvalidAssistantInputError(AssistantInputReason.INVALID_RATING) from None
        if len(route) > MAX_ROUTE_LENGTH or not _ROUTE.fullmatch(route):
            raise InvalidAssistantInputError(AssistantInputReason.INVALID_ROUTE)
        if route not in known_routes:
            raise InvalidAssistantInputError(AssistantInputReason.UNKNOWN_ROUTE)
        return cls(user_id, parsed_id, parsed_rating, route, created_at)
