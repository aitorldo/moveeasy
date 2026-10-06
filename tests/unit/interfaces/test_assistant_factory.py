"""Cableado del asistente: cuota 03b e interruptor (spec 07a RN-17/18/20/21, AC-03/07/08)."""

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID

import pytest
from pydantic import SecretStr

from moveeasy.application.assistant.ask_assistant import AskAssistantCommand
from moveeasy.application.assistant.errors import (
    AssistantNotEnabledError,
    AssistantQuotaExceededError,
    AssistantUnavailableError,
    UnavailableReason,
)
from moveeasy.application.assistant.llm import LLMChunk
from moveeasy.application.assistant.rag import ContextRetriever
from moveeasy.application.assistant.tools import ToolRegistry
from moveeasy.application.quota import ASSISTANT_KIND
from moveeasy.domain.assistant import DoneEvent, KnowledgeChunk, TokenEvent
from moveeasy.infrastructure.config import ConfigurationError, Settings
from moveeasy.infrastructure.fake_llm import FAKE_ANSWER, FakeLLMClient
from moveeasy.infrastructure.field_help import DEFAULT_FIELD_HELP_PATH, JsonFieldHelpCatalog
from moveeasy.infrastructure.gemini_llm import GeminiLLMClient
from moveeasy.interfaces.api.composition import build_adapters
from moveeasy.interfaces.assistant_wiring import AssistantFactory, build_llm_client
from tests.settings_helpers import FAKE_GEMINI_KEY, pro_settings
from tests.unit.application.assistant_fakes import ScriptedLLM
from tests.unit.application.auth_fakes import (
    FixedClock,
    InMemoryUsageQuotaRepository,
    InMemoryUserRepository,
)

pytestmark = pytest.mark.anyio
USER = UUID(int=7)
NOW = datetime(2026, 10, 6, 12, 0, tzinfo=UTC)


@pytest.fixture
def anyio_backend():
    return "asyncio"


class StubRetriever(ContextRetriever):
    def __init__(self, chunks=()):
        self.chunks = list(chunks)

    async def retrieve(self, query):
        return list(self.chunks)


CHUNK = KnowledgeChunk("vajilla:1", "vajilla", "Vajilla", "Envuelve los platos.", "v.md", "S", 0.9)


def factory(llm, *, chunks=(CHUNK,), quota_limit=2, **settings):
    quota, users = InMemoryUsageQuotaRepository(), InMemoryUserRepository()
    config = Settings(app_env="dev", assistant_daily_message_quota=quota_limit, **settings)  # type: ignore[arg-type]
    built = AssistantFactory(
        config,
        llm=llm,
        retriever=StubRetriever(chunks),
        tools=ToolRegistry(),
        catalog=JsonFieldHelpCatalog(DEFAULT_FIELD_HELP_PATH),
        moves=None,  # type: ignore[arg-type]  # con el registro vacío no se consulta (07b-D7)
        quota=quota,
        users=users,
        clock=FixedClock(NOW),
        system_prompt="Eres el asistente.",
    )
    return built, quota


def command(text="¿Cómo empaqueto la vajilla?"):
    return AskAssistantCommand(USER, "req-1", [("user", text)], "/moves")


async def ask(built, text="¿Cómo empaqueto la vajilla?"):
    return [e async for e in built.for_user(USER).execute(command(text))]


async def test_each_message_reserves_one_unit_and_the_limit_is_enforced_before_any_event():
    built, quota = factory(ScriptedLLM(*[[LLMChunk("Hola")] for _ in range(3)]))
    for _ in range(2):
        assert isinstance((await ask(built))[-1], DoneEvent)
    assert quota.counts == {(USER, ASSISTANT_KIND, NOW.date()): 2}
    with pytest.raises(AssistantQuotaExceededError) as error:
        await ask(built)  # AC-07: sale en el primer `anext`, antes de emitir nada
    assert error.value.status.limit == 2 and error.value.status.used == 2


async def test_ac03_a_fixed_answer_does_not_consume_quota():
    llm = ScriptedLLM()
    built, quota = factory(llm, chunks=())
    events = await ask(built)
    assert isinstance(events[0], TokenEvent) and quota.calls == [] and llm.requests == []


async def test_a_provider_that_is_down_refunds_the_unit():
    llm = ScriptedLLM(AssistantUnavailableError(UnavailableReason.PROVIDER_LIMIT))
    built, quota = factory(llm)
    with pytest.raises(AssistantUnavailableError):
        await ask(built)
    assert quota.counts[(USER, ASSISTANT_KIND, NOW.date())] == 0 and quota.calls == [
        "reserve",
        "release",
    ]


async def test_the_global_switch_blocks_without_touching_counters_or_the_llm():
    llm = ScriptedLLM()
    built, quota = factory(llm, assistant_enabled=False)
    with pytest.raises(AssistantNotEnabledError):
        built.for_user(USER)
    assert quota.calls == [] and llm.requests == []


async def test_a_user_override_of_zero_disables_the_chat_for_that_user_only():
    built, quota = factory(ScriptedLLM([LLMChunk("Hola")]))
    users = built._users  # noqa: SLF001
    users.assistant_overrides[USER] = 0
    with pytest.raises(AssistantNotEnabledError):
        await ask(built)
    assert quota.calls == []


# --- Selección de adaptadores ---------------------------------------------------------------------


async def test_dev_uses_the_fake_llm_even_with_a_key_and_it_streams_a_simulated_answer():
    settings = Settings(app_env="dev", gemini_api_key=SecretStr(FAKE_GEMINI_KEY))
    llm = build_llm_client(settings)
    assert isinstance(llm, FakeLLMClient)
    chunks = [c async for c in llm.stream(SimpleNamespace(messages=()))]  # type: ignore[arg-type]
    assert "".join(c.text for c in chunks) == FAKE_ANSWER and chunks[-1].usage is not None


def test_pro_uses_gemini_and_missing_key_is_a_configuration_error():
    assert isinstance(build_llm_client(pro_settings()), GeminiLLMClient)
    broken = SimpleNamespace(app_env="pro", gemini_api_key=None)
    with pytest.raises(ConfigurationError):
        build_llm_client(broken)  # type: ignore[arg-type]


async def test_dev_without_a_database_answers_unavailable_instead_of_breaking():
    adapters = build_adapters(Settings(app_env="dev"))
    with pytest.raises(AssistantUnavailableError) as error:
        await ask(adapters.assistant_factory)
    assert error.value.reason is UnavailableReason.STORAGE
