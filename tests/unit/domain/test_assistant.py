"""Spec 07a §4 y §12.1: validación de ChatMessage, Conversation, ScreenContext y eventos."""

from uuid import UUID, uuid4

import pytest

from moveeasy.domain.assistant import (
    AssistantInputReason,
    ChatMessage,
    ChatRole,
    Citation,
    Conversation,
    DoneEvent,
    FieldHelp,
    InvalidAssistantInputError,
    KnowledgeChunk,
    ScreenContext,
    Usage,
)

MAX = 1000
KNOWN = {
    "/moves": frozenset({"name", "move_date"}),
    "/moves/[id]/rooms/[roomId]": frozenset({"quantity"}),
    "/": frozenset(),
}


def message(role="user", content="Hola", max_chars=MAX):
    return ChatMessage.create(role, content, max_chars=max_chars)


def reason_of(call):
    with pytest.raises(InvalidAssistantInputError) as error:
        call()
    return error.value.reason


# --- ChatMessage (RN-01, RN-03) -------------------------------------------------------------


def test_a_valid_message_is_stripped():
    assert (
        message(content="  ¿Cómo empaqueto la vajilla?  \n").content
        == "¿Cómo empaqueto la vajilla?"
    )


@pytest.mark.parametrize("content", ["", "   ", "\n\t \n", "​", "​‍ ⁠", "\x00\x07"])
def test_empty_or_invisible_messages_are_rejected(content):
    assert reason_of(lambda: message(content=content)) is AssistantInputReason.EMPTY_MESSAGE


def test_the_length_limit_is_exact():
    assert len(message(content="a" * MAX).content) == MAX
    assert (
        reason_of(lambda: message(content="a" * (MAX + 1))) is AssistantInputReason.MESSAGE_TOO_LONG
    )


def test_the_limit_counts_characters_after_stripping_and_not_bytes():
    assert len(message(content="ñ" * MAX).content) == MAX  # 2 bytes cada una, 1000 caracteres
    assert len(message(content="   " + "a" * MAX + "   ").content) == MAX
    assert len(message(content="😀" * 10, max_chars=10).content) == 10


@pytest.mark.parametrize("role", ["system", "tool", "developer", "", "USER", "model"])
def test_only_user_and_assistant_roles_are_accepted(role):
    assert reason_of(lambda: message(role=role)) is AssistantInputReason.INVALID_ROLE


def test_control_characters_are_removed_but_newlines_and_tabs_are_kept():
    assert message(content="a\x00b\x07c\nd\te").content == "abc\nd\te"


def test_unicode_text_is_preserved():
    assert message(content="Ünï©ødé 日本語 😀").content == "Ünï©ødé 日本語 😀"


def test_errors_never_contain_the_message_text():
    secret = "mi-dni-12345678Z " + "x" * MAX
    with pytest.raises(InvalidAssistantInputError) as error:
        message(content=secret)
    assert "12345678Z" not in str(error.value)


# --- Conversation (RN-02) ---------------------------------------------------------------------


def convo(*roles, max_messages=20):
    return Conversation.create([message(r) for r in roles], max_messages=max_messages)


def test_a_conversation_must_end_with_a_user_message():
    assert convo("user").last_user_message.content == "Hola"
    assert convo("user", "assistant", "user").history == (message("user"), message("assistant"))
    assert (
        reason_of(lambda: convo("user", "assistant")) is AssistantInputReason.LAST_MESSAGE_NOT_USER
    )


def test_an_empty_conversation_is_rejected():
    assert reason_of(lambda: convo()) is AssistantInputReason.EMPTY_CONVERSATION


def test_the_history_limit_is_exact_and_never_truncates_silently():
    assert len(convo(*(["user"] * 20)).messages) == 20
    assert reason_of(lambda: convo(*(["user"] * 21))) is AssistantInputReason.TOO_MANY_MESSAGES


def test_two_assistant_messages_in_a_row_at_the_end_are_rejected():
    assert (
        reason_of(lambda: convo("user", "assistant", "assistant", "user"))
        is AssistantInputReason.CONSECUTIVE_ASSISTANT_MESSAGES
    )
    assert convo("assistant", "user", "assistant", "user")  # alternancia no obligatoria
    assert convo("user", "user", "assistant", "user")


# --- ScreenContext (RN-08) --------------------------------------------------------------------


def screen(route="/moves", field=None, move=None):
    return ScreenContext.create(route, field, move, known_routes=KNOWN)


def test_known_route_with_known_field_and_move_id():
    move = str(uuid4())
    ctx = screen("/moves", "move_date", move)
    assert (ctx.route, ctx.field_id, ctx.move_id) == ("/moves", "move_date", UUID(move))
    assert screen("/") == ScreenContext("/", None, None)
    assert screen("/moves/[id]/rooms/[roomId]", "quantity").field_id == "quantity"


@pytest.mark.parametrize(
    ("route", "reason"),
    [
        ("/rooms/new", AssistantInputReason.UNKNOWN_ROUTE),
        ("/moves/123/rooms/456", AssistantInputReason.UNKNOWN_ROUTE),
        ("", AssistantInputReason.INVALID_ROUTE),
        ("moves", AssistantInputReason.INVALID_ROUTE),
        ("/Moves", AssistantInputReason.UNKNOWN_ROUTE),
        ("/moves?x=1", AssistantInputReason.INVALID_ROUTE),
        ("/../etc/passwd", AssistantInputReason.INVALID_ROUTE),
        ("/" + "a" * 200, AssistantInputReason.INVALID_ROUTE),
    ],
)
def test_unknown_or_malformed_routes_are_rejected(route, reason):
    assert reason_of(lambda: screen(route)) is reason


@pytest.mark.parametrize(
    ("field", "reason"),
    [
        ("inexistente", AssistantInputReason.UNKNOWN_FIELD),
        ("quantity", AssistantInputReason.UNKNOWN_FIELD),  # existe, pero en otra ruta
        ("Move Date", AssistantInputReason.INVALID_FIELD_ID),
        ("", AssistantInputReason.INVALID_FIELD_ID),
        ("1abc", AssistantInputReason.INVALID_FIELD_ID),
        ("a" * 65, AssistantInputReason.INVALID_FIELD_ID),
    ],
)
def test_unknown_or_malformed_fields_are_rejected(field, reason):
    assert reason_of(lambda: screen("/moves", field)) is reason


@pytest.mark.parametrize("move", ["no-es-uuid", "", "123", "' OR 1=1 --"])
def test_a_malformed_move_id_is_rejected(move):
    assert reason_of(lambda: screen("/moves", None, move)) is AssistantInputReason.INVALID_MOVE_ID


# --- Resto de value objects --------------------------------------------------------------------


def test_field_help_requires_text():
    assert FieldHelp("move_date", "/moves", "Fecha", "Día de la mudanza").examples == ()
    with pytest.raises(ValueError, match="label"):
        FieldHelp("move_date", "/moves", " ", "Día")


def test_a_citation_never_carries_the_chunk_text():
    chunk = KnowledgeChunk(
        "c1", "doc-vajilla", "Vajilla", "texto largo del fragmento", "docs/vajilla", "Cajas", 0.9
    )
    citation = Citation.of(chunk)
    assert citation == Citation("doc-vajilla", "Vajilla", "docs/vajilla")
    assert not hasattr(citation, "text")


def test_usage_adds_up():
    assert Usage(10, 5) + Usage(3, 2) == Usage(13, 7)
    assert DoneEvent(uuid4()).usage == Usage(0, 0)


def test_chat_roles_are_closed():
    assert {r.value for r in ChatRole} == {"user", "assistant"}


# --- AssistantFeedback (D8) ----------------------------------------------------------------------


def test_feedback_keeps_only_metadata_and_validates_every_field():
    from datetime import UTC, datetime

    from moveeasy.domain.assistant import AssistantFeedback, FeedbackRating

    user, message_id, now = uuid4(), uuid4(), datetime(2026, 10, 6, tzinfo=UTC)

    def make(**kw):
        args = {"message_id": str(message_id), "rating": "up", "route": "/moves"} | kw
        return AssistantFeedback.create(user, created_at=now, known_routes=KNOWN, **args)

    ok = make()
    assert (ok.user_id, ok.message_id, ok.rating, ok.route) == (
        user,
        message_id,
        FeedbackRating.UP,
        "/moves",
    )
    assert not hasattr(ok, "text") and not hasattr(ok, "content")
    assert reason_of(lambda: make(rating="mal")) is AssistantInputReason.INVALID_RATING
    assert reason_of(lambda: make(message_id="x")) is AssistantInputReason.INVALID_MESSAGE_ID
    assert reason_of(lambda: make(route="/nope")) is AssistantInputReason.UNKNOWN_ROUTE
    assert reason_of(lambda: make(route="no")) is AssistantInputReason.INVALID_ROUTE
