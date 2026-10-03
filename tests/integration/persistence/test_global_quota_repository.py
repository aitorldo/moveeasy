"""Reserva atómica usuario + tope global (spec 03b, RN-3, RN-5, RN-7, CA-3, CA-4)."""

import asyncio
from datetime import date, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text

from moveeasy.application.dto import ReservationOutcome
from moveeasy.application.errors import UserNotFoundError
from moveeasy.infrastructure.persistence.repositories import (
    SqlUsageQuotaRepository,
    SqlUserRepository,
)

pytestmark = pytest.mark.anyio
DAY = date(2026, 10, 5)
GRANTED = ReservationOutcome.GRANTED
USER_EXHAUSTED = ReservationOutcome.USER_EXHAUSTED
GLOBAL_EXHAUSTED = ReservationOutcome.GLOBAL_EXHAUSTED


@pytest.fixture
async def setup(session_factory, make_user):
    users = SqlUserRepository(session_factory)
    a, b = make_user(), make_user()
    await users.add(a)
    await users.add(b)
    return SqlUsageQuotaRepository(session_factory), a, b


async def reserve(quota, user, *, user_limit, cap, day=DAY):
    return await quota.reserve_with_global_cap(user.id, "analysis", day, user_limit, cap)


async def test_reservation_user_without_override_takes_global_and_user(setup):
    """RN-3: sin override se reservan las dos unidades."""
    quota, user, _ = setup
    assert await reserve(quota, user, user_limit=3, cap=10) == GRANTED
    assert await quota.used(user.id, "analysis", DAY) == 1
    assert await quota.global_used("analysis", DAY) == 1


async def test_reservation_user_with_override_skips_global(setup):
    """RN-3, CA-4: global_cap=None (usuario con override) no toca ni lee el contador global."""
    quota, user, _ = setup
    assert await reserve(quota, user, user_limit=3, cap=None) == GRANTED
    assert await quota.used(user.id, "analysis", DAY) == 1
    assert await quota.global_used("analysis", DAY) == 0


async def test_global_exhausted_is_reported_without_touching_the_user_counter(setup):
    quota, user, other = setup
    assert await reserve(quota, user, user_limit=5, cap=1) == GRANTED
    assert await reserve(quota, other, user_limit=5, cap=1) == GLOBAL_EXHAUSTED
    assert await quota.used(other.id, "analysis", DAY) == 0
    assert await quota.global_used("analysis", DAY) == 1


async def test_second_counter_failure_rolls_back_first(setup):
    """RN-3 / caso límite: el usuario agotado revierte la unidad global ya reservada."""
    quota, user, _ = setup
    assert await reserve(quota, user, user_limit=1, cap=10) == GRANTED
    for _ in range(3):
        assert await reserve(quota, user, user_limit=1, cap=10) == USER_EXHAUSTED
    assert await quota.global_used("analysis", DAY) == 1  # solo la primera
    assert await quota.used(user.id, "analysis", DAY) == 1


async def test_second_counter_failure_by_missing_user_rolls_back_global(setup):
    quota, _, _ = setup
    with pytest.raises(UserNotFoundError):
        await quota.reserve_with_global_cap(uuid4(), "analysis", DAY, 5, 10)
    assert await quota.global_used("analysis", DAY) == 0


async def test_zero_global_cap_and_zero_user_limit_short_circuit_before_the_database(
    setup, session_factory
):
    """(a) El INSERT ... ON CONFLICT no evalúa el WHERE en la inserción: con límite 0 el primer
    uso del día habría reservado una unidad. Se corta antes de abrir ninguna sesión."""
    _, user, _ = setup

    def explode():
        raise AssertionError("no debe tocar la base de datos")

    quota = SqlUsageQuotaRepository(explode)  # type: ignore[arg-type]
    assert await reserve(quota, user, user_limit=3, cap=0) == GLOBAL_EXHAUSTED
    assert await reserve(quota, user, user_limit=0, cap=10) == USER_EXHAUSTED
    assert await reserve(quota, user, user_limit=0, cap=None) == USER_EXHAUSTED
    # y comprobado contra la BD real: nada se escribió
    real = SqlUsageQuotaRepository(session_factory)
    assert await real.global_used("analysis", DAY) == 0
    assert await real.used(user.id, "analysis", DAY) == 0


async def test_release_returns_both_units_and_never_goes_below_zero(setup):
    """(b) GREATEST(count-1, 0) en ambos contadores, con el día de la reserva."""
    quota, user, _ = setup
    await reserve(quota, user, user_limit=3, cap=10)
    await quota.release_with_global_cap(user.id, "analysis", DAY, release_global=True)
    await quota.release_with_global_cap(user.id, "analysis", DAY, release_global=True)  # a 0
    assert await quota.used(user.id, "analysis", DAY) == 0
    assert await quota.global_used("analysis", DAY) == 0


async def test_release_only_touches_the_reserved_day(setup):
    """(b) Si la reserva fue a las 23:59:59 y la devolución ya es otro día, se devuelve en el día
    de la reserva y el contador del día nuevo no se toca."""
    quota, user, _ = setup
    tomorrow = DAY + timedelta(days=1)
    await reserve(quota, user, user_limit=3, cap=10, day=DAY)
    await reserve(quota, user, user_limit=3, cap=10, day=tomorrow)
    await quota.release_with_global_cap(user.id, "analysis", DAY, release_global=True)
    assert await quota.used(user.id, "analysis", DAY) == 0
    assert await quota.global_used("analysis", DAY) == 0
    assert await quota.used(user.id, "analysis", tomorrow) == 1
    assert await quota.global_used("analysis", tomorrow) == 1


async def test_release_without_global_leaves_the_global_counter_alone(setup):
    quota, user, other = setup
    await reserve(quota, other, user_limit=3, cap=10)  # una unidad global de otro usuario
    await reserve(quota, user, user_limit=3, cap=None)  # usuario con override
    await quota.release_with_global_cap(user.id, "analysis", DAY, release_global=False)
    assert await quota.used(user.id, "analysis", DAY) == 0
    assert await quota.global_used("analysis", DAY) == 1


async def test_release_for_deleted_user_does_not_fail(setup, session_factory):
    """(c) El usuario se borró (cuenta eliminada) mientras Gemini respondía: devolver no es un 500
    y la unidad global sí se devuelve."""
    quota, user, _ = setup
    await reserve(quota, user, user_limit=3, cap=10)
    assert await SqlUserRepository(session_factory).delete(user.id) is True
    await quota.release_with_global_cap(user.id, "analysis", DAY, release_global=True)
    assert await quota.global_used("analysis", DAY) == 0


async def test_lowering_limit_below_usage_rejects_without_negative_counters(setup):
    """RN-7: con el límite por debajo del consumo se rechaza, sin errores ni negativos."""
    quota, user, _ = setup
    for _ in range(3):
        assert await reserve(quota, user, user_limit=5, cap=10) == GRANTED
    assert await reserve(quota, user, user_limit=2, cap=10) == USER_EXHAUSTED
    assert await reserve(quota, user, user_limit=5, cap=2) == GLOBAL_EXHAUSTED
    assert await quota.used(user.id, "analysis", DAY) == 3
    assert await quota.global_used("analysis", DAY) == 3


async def test_global_cap_is_atomic_under_concurrency(setup, session_factory, make_user):
    """CA-3 y (d): 60 peticiones de 12 usuarios con tope 10: exactamente 10 concedidas, ni un
    interbloqueo (el wait_for fallaría) ni se supera el tope ni quedan reservas a medias."""
    quota, _, _ = setup
    users = SqlUserRepository(session_factory)
    people = [make_user() for _ in range(12)]
    for p in people:
        await users.add(p)
    calls = [reserve(quota, people[i % 12], user_limit=100, cap=10) for i in range(60)]
    results = await asyncio.wait_for(asyncio.gather(*calls), timeout=30)
    assert results.count(GRANTED) == 10
    assert results.count(GLOBAL_EXHAUSTED) == 50
    assert await quota.global_used("analysis", DAY) == 10
    total_users = sum([await quota.used(p.id, "analysis", DAY) for p in people])
    assert total_users == 10


async def test_concurrent_reserve_and_release_do_not_deadlock_nor_overshoot(setup):
    """(d) Mezcla de reservas y devoluciones de un mismo usuario: orden de bloqueo coherente
    (global y luego usuario) en ambas operaciones."""
    quota, user, other = setup
    calls = []
    for i in range(40):
        calls.append(reserve(quota, user if i % 2 else other, user_limit=4, cap=6))
        calls.append(quota.release_with_global_cap(user.id, "analysis", DAY, release_global=True))
    await asyncio.wait_for(asyncio.gather(*calls), timeout=30)
    assert 0 <= await quota.global_used("analysis", DAY) <= 6
    assert 0 <= await quota.used(user.id, "analysis", DAY) <= 4
    assert 0 <= await quota.used(other.id, "analysis", DAY) <= 4


async def test_override_user_is_not_affected_by_an_exhausted_global_cap(setup):
    """CA-4: con el tope agotado, un usuario con override (cap=None) sigue hasta su cuota."""
    quota, user, other = setup
    assert await reserve(quota, user, user_limit=5, cap=1) == GRANTED
    assert await reserve(quota, other, user_limit=2, cap=None) == GRANTED
    assert await reserve(quota, other, user_limit=2, cap=None) == GRANTED
    assert await reserve(quota, other, user_limit=2, cap=None) == USER_EXHAUSTED
    assert await quota.global_used("analysis", DAY) == 1


async def test_counters_are_clean_for_a_new_utc_day(setup):
    """Caso límite: cambio de día UTC, ambos contadores arrancan de cero sin tareas."""
    quota, user, _ = setup
    assert await reserve(quota, user, user_limit=1, cap=1) == GRANTED
    assert await reserve(quota, user, user_limit=1, cap=1) == GLOBAL_EXHAUSTED
    assert await reserve(quota, user, user_limit=1, cap=1, day=DAY + timedelta(days=1)) == GRANTED


async def test_global_counter_check_constraint_blocks_negative_values(setup, engine):
    async with engine.connect() as conn:
        with pytest.raises(Exception, match="global_usage_counters_count_non_negative"):
            await conn.execute(
                text("INSERT INTO moveeasy.global_usage_counters VALUES ('2026-10-05','x',-1)")
            )
