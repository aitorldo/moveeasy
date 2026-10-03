"""SqlUsageQuotaRepository (spec 03, RN-17): reserva atómica por usuario, fecha UTC y tipo."""

import asyncio
from datetime import date, timedelta
from uuid import uuid4

import pytest

from moveeasy.application.errors import UserNotFoundError
from moveeasy.infrastructure.persistence.repositories import (
    SqlUsageQuotaRepository,
    SqlUserRepository,
)

pytestmark = pytest.mark.anyio
DAY = date(2026, 10, 5)


@pytest.fixture
async def setup(session_factory, make_user):
    users = SqlUserRepository(session_factory)
    a, b = make_user(), make_user()
    await users.add(a)
    await users.add(b)
    return SqlUsageQuotaRepository(session_factory), a, b


async def test_reserve_counts_up_to_the_limit_then_refuses(setup):
    quota, user, _ = setup
    assert [await quota.reserve(user.id, "analysis", DAY, 3) for _ in range(4)] == [1, 2, 3, None]
    assert await quota.used(user.id, "analysis", DAY) == 3


async def test_quota_reserve_is_atomic_under_concurrency(setup):
    quota, user, _ = setup
    results = await asyncio.gather(*(quota.reserve(user.id, "analysis", DAY, 5) for _ in range(25)))
    granted = [r for r in results if r is not None]
    assert sorted(granted) == [1, 2, 3, 4, 5]
    assert await quota.used(user.id, "analysis", DAY) == 5


async def test_release_returns_one_unit_and_never_goes_below_zero(setup):
    quota, user, _ = setup
    await quota.reserve(user.id, "analysis", DAY, 2)
    await quota.release(user.id, "analysis", DAY)
    await quota.release(user.id, "analysis", DAY)  # ya a 0: no se vuelve negativo
    assert await quota.used(user.id, "analysis", DAY) == 0
    assert await quota.reserve(user.id, "analysis", DAY, 2) == 1


async def test_quota_is_per_user_per_day_and_per_kind(setup):
    quota, a, b = setup
    await quota.reserve(a.id, "analysis", DAY, 1)
    assert await quota.reserve(a.id, "analysis", DAY, 1) is None
    assert await quota.reserve(b.id, "analysis", DAY, 1) == 1  # otro usuario
    assert await quota.reserve(a.id, "analysis", DAY + timedelta(days=1), 1) == 1  # otro día UTC
    assert await quota.reserve(a.id, "other", DAY, 1) == 1  # otro tipo
    assert await quota.used(b.id, "analysis", DAY) == 1


async def test_reserve_with_zero_limit_refuses(setup):
    quota, user, _ = setup
    assert await quota.reserve(user.id, "analysis", DAY, 0) is None
    assert await quota.used(user.id, "analysis", DAY) == 0


async def test_reserve_for_missing_user_raises_user_not_found(setup):
    quota, _, _ = setup
    with pytest.raises(UserNotFoundError):  # usuario borrado con access token vivo: nunca un 500
        await quota.reserve(uuid4(), "analysis", DAY, 5)
