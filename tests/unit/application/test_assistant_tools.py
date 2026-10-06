"""Registro de herramientas (spec 07a §5, AC-12) y SubmitAssistantFeedback (D8)."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from moveeasy.application.assistant.feedback import SubmitAssistantFeedback
from moveeasy.application.assistant.tools import (
    ToolContext,
    ToolFailure,
    ToolFailureCode,
    ToolRegistry,
    ToolSuccess,
)
from moveeasy.domain.assistant import FeedbackRating, FieldHelp, InvalidAssistantInputError
from tests.unit.application.assistant_fakes import (
    EchoTool,
    InMemoryFeedbackRepository,
    InMemoryFieldHelpCatalog,
)
from tests.unit.application.auth_fakes import FixedClock

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_the_registry_starts_empty_and_returns_specs_in_a_deterministic_order():
    registry = ToolRegistry()
    assert registry.is_empty() and registry.specs() == () and registry.get("x") is None
    registry.register(EchoTool("zeta"))
    registry.register(EchoTool("alfa"))
    assert [s.name for s in registry.specs()] == ["alfa", "zeta"] and not registry.is_empty()


def test_names_must_be_unique_and_unknown_tools_are_not_available():
    registry = ToolRegistry()
    registry.register(EchoTool("a"))
    with pytest.raises(ValueError, match="duplicada"):
        registry.register(EchoTool("a"))
    assert registry.get("inventada") is None  # el LLM no puede invocar lo que no está (07b-RA-06)


async def test_a_tool_receives_the_server_side_context_and_never_a_user_id_argument():
    tool = EchoTool()
    assert "user_id" not in str(tool.spec.input_schema)
    context = ToolContext(UUID(int=7), "req-1")
    result = await tool.execute(context, {"a": 1})
    assert result == ToolSuccess({"echo": {"a": 1}}) and tool.calls[0][0].user_id == UUID(int=7)
    assert (context.locale, context.default_move_id) == ("es", None)


def test_failure_codes_are_the_closed_set_of_the_spec():
    assert {c.value for c in ToolFailureCode} == {"not_found", "invalid_args", "unavailable"}
    assert ToolFailure(ToolFailureCode.NOT_FOUND, "No encontrado").user_message == "No encontrado"


# --- Feedback ------------------------------------------------------------------------------------

HELP = FieldHelp("move_date", "/moves", "Fecha", "El día")


async def test_feedback_stores_only_metadata():
    repo = InMemoryFeedbackRepository()
    use_case = SubmitAssistantFeedback(
        repo, InMemoryFieldHelpCatalog([HELP]), FixedClock(datetime(2026, 10, 6, tzinfo=UTC))
    )
    user, message = uuid4(), uuid4()
    await use_case.execute(user, str(message), "down", "/moves")
    (saved,) = repo.items
    assert (saved.user_id, saved.message_id, saved.rating, saved.route) == (
        user,
        message,
        FeedbackRating.DOWN,
        "/moves",
    )
    assert saved.created_at == datetime(2026, 10, 6, tzinfo=UTC)
    assert set(saved.__dataclass_fields__) == {
        "user_id",
        "message_id",
        "rating",
        "route",
        "created_at",
    }


@pytest.mark.parametrize(
    ("rating", "route", "message"),
    [("meh", "/moves", None), ("up", "/nope", None), ("up", "/moves", "x")],
)
async def test_invalid_feedback_is_rejected_and_nothing_is_saved(rating, route, message):
    repo = InMemoryFeedbackRepository()
    use_case = SubmitAssistantFeedback(repo, InMemoryFieldHelpCatalog([HELP]), FixedClock())
    with pytest.raises(InvalidAssistantInputError):
        await use_case.execute(uuid4(), message or str(uuid4()), rating, route)
    assert repo.items == []
