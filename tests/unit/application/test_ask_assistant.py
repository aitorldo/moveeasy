"""AskAssistant (spec 07a §5, §12.1) con dobles: validación, contexto, eventos y logs."""

import logging
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from moveeasy.application.assistant.ask_assistant import (
    AskAssistant,
    AskAssistantCommand,
    AssistantLimits,
)
from moveeasy.application.assistant.errors import AssistantUnavailableError, UnavailableReason
from moveeasy.application.assistant.tools import ToolRegistry
from moveeasy.domain.assistant import (
    AssistantInputReason,
    Citation,
    CitationEvent,
    DoneEvent,
    FieldHelp,
    InvalidAssistantInputError,
    TokenEvent,
    Usage,
)
from moveeasy.domain.inventory import Move
from tests.unit.application.assistant_fakes import (
    EchoTool,
    InMemoryFieldHelpCatalog,
    ScriptedAgent,
)
from tests.unit.application.inventory_fakes import InMemoryInventory, InMemoryMoveRepository

pytestmark = pytest.mark.anyio
USER, OTHER = UUID(int=1), UUID(int=2)
SECRET = "mi-numero-de-tarjeta-4111-1111-1111-1111"
HELP = FieldHelp("move_date", "/moves", "Fecha", "El día de la mudanza.")
EVENTS = [
    TokenEvent("Hola"),
    CitationEvent(Citation("vajilla", "Vajilla", "data/knowledge/vajilla.md")),
    DoneEvent(UUID(int=99), Usage(120, 30)),
]


@pytest.fixture
def anyio_backend():
    return "asyncio"


def build(agent=None, tools=None, moves=None, helps=(HELP,), extra_routes=("/",)):
    agent = agent or ScriptedAgent(EVENTS)
    db = InMemoryInventory()
    repo = moves or InMemoryMoveRepository(db)
    use_case = AskAssistant(
        agent,
        InMemoryFieldHelpCatalog(helps, extra_routes),
        tools or ToolRegistry(),
        repo,
        AssistantLimits(max_message_chars=100, max_history_messages=4),
    )
    return use_case, agent, db


def command(messages=(("user", "¿Qué pongo aquí?"),), route="/moves", field_id=None, move_id=None):
    return AskAssistantCommand(USER, "req-1", messages, route, field_id, move_id)


async def collect(use_case, cmd):
    return [event async for event in use_case.execute(cmd)]


async def test_happy_path_streams_the_agent_events_unchanged():
    use_case, agent, _ = build()
    assert await collect(use_case, command()) == EVENTS
    (request,) = agent.requests
    assert request.user_id == USER and request.request_id == "req-1"
    assert request.conversation.last_user_message.content == "¿Qué pongo aquí?"


async def test_the_field_help_comes_from_the_catalog_when_a_field_is_given():
    use_case, agent, _ = build()
    await collect(use_case, command(field_id="move_date"))
    request = agent.requests[0]
    assert request.field_help == HELP and request.route_help == ()  # RN-07


async def test_without_a_field_the_route_help_is_extra_context():
    use_case, agent, _ = build()
    await collect(use_case, command())
    request = agent.requests[0]
    assert request.field_help is None and request.route_help == (HELP,)  # RN-09


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"messages": (("user", "   "),)}, AssistantInputReason.EMPTY_MESSAGE),
        ({"messages": (("user", "a" * 101),)}, AssistantInputReason.MESSAGE_TOO_LONG),
        ({"messages": (("user", "a"),) * 5}, AssistantInputReason.TOO_MANY_MESSAGES),
        ({"messages": (("system", "hola"),)}, AssistantInputReason.INVALID_ROLE),
        ({"messages": (("tool", "resultado"), ("user", "a"))}, AssistantInputReason.INVALID_ROLE),
        (
            {"messages": (("user", "a"), ("assistant", "b"))},
            AssistantInputReason.LAST_MESSAGE_NOT_USER,
        ),
        ({"messages": ()}, AssistantInputReason.EMPTY_CONVERSATION),
        ({"route": "/rooms/new"}, AssistantInputReason.UNKNOWN_ROUTE),
        ({"field_id": "no_existe"}, AssistantInputReason.UNKNOWN_FIELD),
        ({"move_id": "no-uuid"}, AssistantInputReason.INVALID_MOVE_ID),
    ],
)
async def test_invalid_input_is_rejected_before_calling_the_agent(kwargs, reason):
    use_case, agent, _ = build()
    with pytest.raises(InvalidAssistantInputError) as error:
        await collect(use_case, command(**kwargs))
    assert error.value.reason is reason and agent.requests == []


async def test_the_client_cannot_inject_a_user_id_or_tool_results():
    """RN-03: el comando no tiene campo `user_id` del cliente; el id viene de la sesión."""
    fields = set(AskAssistantCommand.__dataclass_fields__)
    assert {"user_id", "request_id"} <= fields  # los pone el servidor
    use_case, _, _ = build()
    with pytest.raises(InvalidAssistantInputError):
        await collect(use_case, command(messages=(("tool", '{"user_id": "otro"}'), ("user", "x"))))


# --- Registro de herramientas (AC-12, D-B7) ----------------------------------------------------


async def test_with_an_empty_registry_the_move_is_never_looked_up():
    class SpyMoves(InMemoryMoveRepository):
        calls = 0

        async def get(self, owner_id, move_id):
            SpyMoves.calls += 1
            return await super().get(owner_id, move_id)

    spy = SpyMoves(InMemoryInventory())
    use_case, agent, _ = build(moves=spy)
    await collect(use_case, command(move_id=str(uuid4())))
    assert SpyMoves.calls == 0 and agent.requests[0].default_move_id is None


async def test_registering_a_tool_does_not_require_changing_ask_assistant():
    """AC-12: el mismo caso de uso sigue funcionando; solo cambia el contenido del registro."""
    registry = ToolRegistry()
    use_case, agent, db = build(tools=registry)
    await collect(use_case, command())
    registry.register(EchoTool())
    await collect(use_case, command())
    assert len(agent.requests) == 2 and not registry.is_empty()


async def test_with_tools_the_screen_move_is_used_only_if_it_belongs_to_the_user():
    registry = ToolRegistry()
    registry.register(EchoTool())
    use_case, agent, db = build(tools=registry)
    own, other = uuid4(), uuid4()
    now = datetime(2026, 10, 6, tzinfo=UTC)
    db.moves[own] = Move(own, USER, "Mía", None, now, now)
    db.moves[other] = Move(other, OTHER, "Ajena", None, now, now)
    await collect(use_case, command(move_id=str(own)))
    await collect(use_case, command(move_id=str(other)))  # ajena
    await collect(use_case, command(move_id=str(uuid4())))  # inexistente
    assert [r.default_move_id for r in agent.requests] == [own, None, None]  # sin error ni pista


# --- Fallos y logs ------------------------------------------------------------------------------


async def test_agent_errors_propagate_and_are_logged_by_type_only(caplog):
    caplog.set_level(logging.INFO, logger="moveeasy.assistant")
    error = AssistantUnavailableError(UnavailableReason.PROVIDER_LIMIT)
    use_case, _, _ = build(ScriptedAgent([TokenEvent("a")], error=error))
    with pytest.raises(AssistantUnavailableError):
        await collect(use_case, command(messages=(("user", SECRET),)))
    assert "result=AssistantUnavailableError" in caplog.text
    assert SECRET not in caplog.text and "4111" not in caplog.text


async def test_the_log_has_metrics_but_never_the_message_or_the_answer(caplog):
    caplog.set_level(logging.INFO, logger="moveeasy.assistant")
    use_case, _, _ = build()
    await collect(use_case, command(messages=(("user", SECRET),)))
    text = caplog.text
    assert "request_id=req-1" in text and f"user_id={USER}" in text
    assert "input_tokens=120" in text and "output_tokens=30" in text and "citations=1" in text
    assert SECRET not in text and "Hola" not in text  # A09: ni la pregunta ni la respuesta
