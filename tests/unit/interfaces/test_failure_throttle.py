"""FailureThrottle (spec 03, RN-9): solo cuentan los fallos y no se supera el límite en ráfaga."""

import pytest

from moveeasy.interfaces.api.rate_limiting import FailureThrottle, RateLimitExceededError

RATE = "3/15 minutes"


def throttle(rate=RATE) -> FailureThrottle:
    return FailureThrottle(rate)


def fail(t: FailureThrottle, key: str) -> None:
    t.begin(key).failure()


def test_blocks_after_n_failures_even_if_the_next_attempt_would_succeed():
    t = throttle()
    for _ in range(3):
        fail(t, "a")
    with pytest.raises(RateLimitExceededError) as info:
        t.begin("a")
    assert info.value.retry_after >= 1


def test_successes_do_not_count_and_clear_the_bucket():
    t = throttle()
    fail(t, "a")
    fail(t, "a")
    t.begin("a").success()  # el usuario acertó: se vuelve a empezar
    for _ in range(3):
        fail(t, "a")
    with pytest.raises(RateLimitExceededError):
        t.begin("a")


def test_buckets_are_independent():
    t = throttle()
    for _ in range(3):
        fail(t, "a")
    t.begin("b").success()


def test_concurrent_attempts_in_flight_cannot_exceed_the_limit():
    """Ráfaga: N intentos empiezan antes de que ninguno termine; solo caben `limit`."""
    t = throttle()
    started, refused = [], 0
    for _ in range(20):
        try:
            started.append(t.begin("a"))
        except RateLimitExceededError:
            refused += 1
    assert len(started) == 3 and refused == 17
    for attempt in started:
        attempt.failure()
    with pytest.raises(RateLimitExceededError):
        t.begin("a")


def test_a_released_attempt_frees_its_slot_without_counting():
    t = throttle()
    attempts = [t.begin("a") for _ in range(3)]
    attempts[0].release()  # p. ej. error interno: ni acierto ni fallo
    t.begin("a")  # cabe otro


def test_finishing_an_attempt_twice_is_harmless():
    t = throttle()
    attempt = t.begin("a")
    attempt.failure()
    attempt.failure()  # no cuenta dos veces
    attempt.release()
    fail(t, "a")
    t.begin("a")  # solo 2 fallos contados: aún cabe uno
