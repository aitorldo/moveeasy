"""Cuota y tope global del asistente (spec 07a RN-18, RN-20, RN-21, AC-07/08) con fakes."""

from datetime import UTC, datetime
from uuid import UUID

import pytest

from moveeasy.application.assistant.errors import (
    AssistantCapacityReachedError,
    AssistantNotEnabledError,
    AssistantQuotaExceededError,
    AssistantUnavailableError,
    UnavailableReason,
)
from moveeasy.application.assistant.llm import LLMChunk, LLMRequest
from moveeasy.application.assistant.quota import QuotaMeteredLLMClient
from moveeasy.application.quota import ANALYSIS_KIND, ASSISTANT_KIND
from tests.unit.application.assistant_fakes import ScriptedLLM
from tests.unit.application.auth_fakes import (
    FixedClock,
    InMemoryUsageQuotaRepository,
    InMemoryUserRepository,
)

pytestmark = pytest.mark.anyio
USER = UUID(int=1)
DAY = datetime(2026, 10, 6, 12, 0, tzinfo=UTC).date()
REQUEST = LLMRequest("s", (), 100)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def metered(llm, quota=None, users=None, *, limit=3, cap=100):
    quota = quota if quota is not None else InMemoryUsageQuotaRepository()
    users = users if users is not None else InMemoryUserRepository()
    clock = FixedClock(datetime(2026, 10, 6, 12, 0, tzinfo=UTC))
    return (
        QuotaMeteredLLMClient(
            llm, quota, users, clock, user_id=USER, default_limit=limit, global_cap=cap
        ),
        quota,
        users,
    )


async def drain(client, request=REQUEST):
    return [chunk async for chunk in client.stream(request)]


async def test_one_message_reserves_one_unit_even_if_the_llm_is_called_several_times():
    """RN-20 y 07b-RA-09: varias iteraciones del agente = UNA unidad."""
    client, quota, _ = metered(ScriptedLLM([LLMChunk("a")], [LLMChunk("b")], [LLMChunk("c")]))
    for _ in range(3):
        await drain(client)
    assert quota.counts == {(USER, ASSISTANT_KIND, DAY): 1}
    assert quota.global_counts == {(ASSISTANT_KIND, DAY): 1}
    assert quota.calls == ["reserve"]


async def test_the_kind_is_apart_from_the_analysis_counters():
    client, quota, _ = metered(ScriptedLLM([LLMChunk("a")]))
    await drain(client)
    assert (USER, ANALYSIS_KIND, DAY) not in quota.counts and quota.global_counts.get(
        (ANALYSIS_KIND, DAY)
    ) is None


@pytest.mark.parametrize("override", [0])
async def test_an_override_of_zero_disables_the_chat_without_touching_counters_or_the_llm(override):
    users = InMemoryUserRepository()
    users.assistant_overrides[USER] = override
    llm = ScriptedLLM([LLMChunk("a")])
    client, quota, _ = metered(llm, users=users)
    with pytest.raises(AssistantNotEnabledError):
        await drain(client)
    assert quota.calls == [] and llm.requests == []


async def test_a_default_quota_of_zero_disables_the_chat_too():
    llm = ScriptedLLM([LLMChunk("a")])
    client, quota, _ = metered(llm, limit=0)
    with pytest.raises(AssistantNotEnabledError):
        await drain(client)
    assert quota.calls == [] and llm.requests == []


async def test_the_analysis_override_does_not_affect_the_chat():
    users = InMemoryUserRepository()
    users.overrides[USER] = 0  # análisis desactivado
    client, quota, _ = metered(ScriptedLLM([LLMChunk("a")]), users=users)
    assert [c.text for c in await drain(client)] == ["a"]


async def test_the_user_quota_is_enforced_with_the_status_for_the_response():
    quota = InMemoryUsageQuotaRepository()
    quota.counts[(USER, ASSISTANT_KIND, DAY)] = 3
    llm = ScriptedLLM([LLMChunk("a")])
    client, _, _ = metered(llm, quota, limit=3)
    with pytest.raises(AssistantQuotaExceededError) as error:
        await drain(client)
    assert (error.value.status.limit, error.value.status.used) == (3, 3)
    assert error.value.status.resets_at.isoformat() == "2026-10-07T00:00:00+00:00"
    assert llm.requests == []  # no se llama al LLM con la cuota agotada


async def test_the_global_cap_is_reached_with_the_reset_time_and_no_cap_value():
    quota = InMemoryUsageQuotaRepository()
    quota.global_counts[(ASSISTANT_KIND, DAY)] = 5
    client, _, _ = metered(ScriptedLLM([LLMChunk("a")]), quota, cap=5)
    with pytest.raises(AssistantCapacityReachedError) as error:
        await drain(client)
    assert error.value.resets_at.isoformat() == "2026-10-07T00:00:00+00:00"
    assert "5" not in str(error.value)  # no revela el tope


async def test_users_with_an_override_neither_consume_nor_suffer_the_global_cap():
    users = InMemoryUserRepository()
    users.assistant_overrides[USER] = 2
    quota = InMemoryUsageQuotaRepository()
    quota.global_counts[(ASSISTANT_KIND, DAY)] = 999  # tope agotado para los demás
    client, _, _ = metered(ScriptedLLM([LLMChunk("a")]), quota, users, cap=5)
    await drain(client)
    assert quota.counts[(USER, ASSISTANT_KIND, DAY)] == 1
    assert quota.global_counts[(ASSISTANT_KIND, DAY)] == 999  # intacto


@pytest.mark.parametrize(
    "reason", [UnavailableReason.PROVIDER_LIMIT, UnavailableReason.PROVIDER_DOWN]
)
async def test_the_unit_is_returned_if_the_provider_processed_nothing(reason):
    """RN-21 y AC-20: límite o caída → se devuelve la unidad y reintentar no cobra doble."""
    quota = InMemoryUsageQuotaRepository()
    first, _, _ = metered(ScriptedLLM(AssistantUnavailableError(reason)), quota)
    with pytest.raises(AssistantUnavailableError):
        await drain(first)
    assert (
        quota.counts[(USER, ASSISTANT_KIND, DAY)] == 0
        and quota.global_counts[(ASSISTANT_KIND, DAY)] == 0
    )
    retry, _, _ = metered(ScriptedLLM([LLMChunk("ok")]), quota)
    await drain(retry)
    assert quota.counts[(USER, ASSISTANT_KIND, DAY)] == 1  # una sola unidad en total


async def test_a_timeout_still_costs_because_the_provider_may_have_processed_it():
    quota = InMemoryUsageQuotaRepository()
    client, _, _ = metered(ScriptedLLM(AssistantUnavailableError(UnavailableReason.TIMEOUT)), quota)
    with pytest.raises(AssistantUnavailableError):
        await drain(client)
    assert quota.counts[(USER, ASSISTANT_KIND, DAY)] == 1


async def test_no_refund_once_the_provider_has_already_answered_something():
    """Un fallo a mitad del stream (o en una iteración posterior) no devuelve la unidad."""
    quota = InMemoryUsageQuotaRepository()
    llm = ScriptedLLM(
        [LLMChunk("parcial"), AssistantUnavailableError(UnavailableReason.PROVIDER_DOWN)]
    )
    client, _, _ = metered(llm, quota)
    with pytest.raises(AssistantUnavailableError):
        await drain(client)
    assert quota.counts[(USER, ASSISTANT_KIND, DAY)] == 1


async def test_no_refund_when_a_later_iteration_fails_after_a_successful_one():
    quota = InMemoryUsageQuotaRepository()
    llm = ScriptedLLM([LLMChunk("a")], AssistantUnavailableError(UnavailableReason.PROVIDER_DOWN))
    client, _, _ = metered(llm, quota)
    await drain(client)
    with pytest.raises(AssistantUnavailableError):
        await drain(client)
    assert quota.counts[(USER, ASSISTANT_KIND, DAY)] == 1
