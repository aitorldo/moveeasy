"""Caché de /health/ready (spec deployment RN-14): como mucho 1 consulta a la BD cada TTL."""

import asyncio

import pytest

from moveeasy.application.ports import ReadinessProbe
from moveeasy.infrastructure.readiness import (
    FAILURE_TTL_SECONDS,
    SUCCESS_TTL_SECONDS,
    CachedReadinessProbe,
)

pytestmark = pytest.mark.anyio


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class CountingProbe(ReadinessProbe):
    """Sonda interna falsa: cuenta consultas y tarda un poco para que haya solape real."""

    def __init__(self, results=(True,), delay=0.02, error=None):
        self.results = list(results)
        self.delay = delay
        self.error = error
        self.calls = 0
        self.in_flight = 0
        self.max_in_flight = 0

    async def check(self) -> bool:
        self.calls += 1
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            await asyncio.sleep(self.delay)
            if self.error:
                raise self.error
            return self.results[min(self.calls, len(self.results)) - 1]
        finally:
            self.in_flight -= 1


def cached(inner, clock=None, **kwargs):
    return CachedReadinessProbe(inner, clock=clock or Clock(), **kwargs)


# --- Valores por defecto -----------------------------------------------------------------------


def test_default_ttls_are_5_seconds_for_success_and_shorter_for_failure():
    assert SUCCESS_TTL_SECONDS == 5.0
    assert 1.0 <= FAILURE_TTL_SECONDS <= 2.0
    assert FAILURE_TTL_SECONDS < SUCCESS_TTL_SECONDS


def test_it_is_a_readiness_probe():
    assert isinstance(cached(CountingProbe()), ReadinessProbe)


# --- Concurrencia: una sola consulta en vuelo --------------------------------------------------


@pytest.mark.parametrize("callers", [2, 10, 100])
async def test_concurrent_calls_produce_one_single_query(callers):
    inner = CountingProbe()
    probe = cached(inner)
    results = await asyncio.gather(*(probe.check() for _ in range(callers)))
    assert results == [True] * callers
    assert inner.calls == 1
    assert inner.max_in_flight == 1


async def test_concurrent_calls_share_a_failure_too():
    inner = CountingProbe(results=(False,))
    probe = cached(inner)
    assert await asyncio.gather(*(probe.check() for _ in range(50))) == [False] * 50
    assert inner.calls == 1


async def test_a_burst_never_has_more_than_one_check_in_flight_even_across_expiries():
    clock = Clock()
    inner = CountingProbe(delay=0.01)
    probe = cached(inner, clock)

    async def caller():
        for _ in range(5):
            await probe.check()
            clock.advance(1.7)  # algunas llamadas caen tras expirar el TTL de éxito

    await asyncio.gather(*(caller() for _ in range(20)))
    assert inner.max_in_flight == 1


# --- TTL de éxito ------------------------------------------------------------------------------


async def test_a_success_is_served_from_cache_until_the_ttl_expires():
    clock = Clock()
    inner = CountingProbe()
    probe = cached(inner, clock)
    assert await probe.check() is True
    for _ in range(20):
        clock.advance(0.2)  # 4 s en total
        assert await probe.check() is True
    assert inner.calls == 1


async def test_after_the_success_ttl_a_new_query_is_made():
    clock = Clock()
    inner = CountingProbe()
    probe = cached(inner, clock)
    await probe.check()
    clock.advance(SUCCESS_TTL_SECONDS + 0.01)
    await probe.check()
    assert inner.calls == 2


async def test_the_success_ttl_boundary_is_exact():
    clock = Clock()
    inner = CountingProbe()
    probe = cached(inner, clock)
    await probe.check()
    clock.advance(SUCCESS_TTL_SECONDS - 0.001)
    await probe.check()
    assert inner.calls == 1
    clock.advance(0.002)
    await probe.check()
    assert inner.calls == 2


# --- TTL de fallo (más corto) ------------------------------------------------------------------


async def test_a_failure_is_cached_briefly_so_a_down_db_is_not_a_queue_of_timeouts():
    clock = Clock()
    inner = CountingProbe(results=(False,))
    probe = cached(inner, clock)
    for _ in range(100):
        assert await probe.check() is False
    assert inner.calls == 1


async def test_after_the_failure_ttl_it_retries_much_sooner_than_for_a_success():
    clock = Clock()
    inner = CountingProbe(results=(False,))
    probe = cached(inner, clock)
    await probe.check()
    clock.advance(FAILURE_TTL_SECONDS + 0.01)  # bastante menos que 5 s
    await probe.check()
    assert inner.calls == 2


async def test_recovery_is_seen_after_the_failure_ttl_and_then_cached_as_success():
    clock = Clock()
    inner = CountingProbe(results=(False, True))
    probe = cached(inner, clock)
    assert await probe.check() is False
    clock.advance(FAILURE_TTL_SECONDS + 0.01)
    assert await probe.check() is True
    clock.advance(SUCCESS_TTL_SECONDS - 0.5)
    assert await probe.check() is True
    assert inner.calls == 2


async def test_a_success_turning_into_a_failure_is_noticed_after_the_success_ttl():
    clock = Clock()
    inner = CountingProbe(results=(True, False))
    probe = cached(inner, clock)
    assert await probe.check() is True
    clock.advance(SUCCESS_TTL_SECONDS + 0.01)
    assert await probe.check() is False


# --- Robustez ----------------------------------------------------------------------------------


async def test_an_exception_in_the_inner_probe_is_a_cached_failure_not_an_error():
    clock = Clock()
    inner = CountingProbe(error=RuntimeError("secreto de conexión"))
    probe = cached(inner, clock)
    assert await probe.check() is False
    assert await probe.check() is False
    assert inner.calls == 1


async def test_the_answer_is_only_a_bool_with_no_error_details():
    for inner in (
        CountingProbe(),
        CountingProbe(results=(False,)),
        CountingProbe(error=ValueError("x")),
    ):
        result = await cached(inner).check()
        assert type(result) is bool


async def test_a_cancelled_check_does_not_poison_the_cache_nor_the_lock():
    clock = Clock()
    inner = CountingProbe(delay=10)
    probe = cached(inner, clock)
    task = asyncio.create_task(probe.check())
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    inner.delay = 0
    assert await asyncio.wait_for(probe.check(), timeout=2) is True  # el lock se liberó
    assert inner.calls == 2


async def test_waiters_still_get_an_answer_when_the_leader_is_cancelled():
    inner = CountingProbe(delay=0.2)
    probe = cached(inner)
    leader = asyncio.create_task(probe.check())
    await asyncio.sleep(0.01)
    waiters = [asyncio.create_task(probe.check()) for _ in range(5)]
    await asyncio.sleep(0.01)
    leader.cancel()
    inner.delay = 0
    assert await asyncio.wait_for(asyncio.gather(*waiters), timeout=3) == [True] * 5
    assert inner.calls <= 2  # el líder cancelado + 1 consulta compartida por los que esperaban


async def test_instances_do_not_share_their_cache():
    a, b = CountingProbe(), CountingProbe()
    await cached(a).check()
    await cached(b).check()
    assert (a.calls, b.calls) == (1, 1)


# --- Validación de TTL -------------------------------------------------------------------------


@pytest.mark.parametrize(("ok", "fail"), [(0, 1), (-1, 1), (5, 0), (5, -1), (1, 2)])
def test_invalid_ttls_are_rejected(ok, fail):
    with pytest.raises(ValueError):
        CachedReadinessProbe(CountingProbe(), success_ttl=ok, failure_ttl=fail)


def test_custom_ttls_are_accepted():
    CachedReadinessProbe(CountingProbe(), success_ttl=10, failure_ttl=3)


async def test_the_answer_is_always_a_bool_even_if_the_inner_probe_returns_something_else():
    class Sloppy(ReadinessProbe):
        async def check(self):
            return "ok"  # truthy, pero no un bool

    result = await cached(Sloppy()).check()
    assert result is True
