"""SqlUserRepository (spec 03 §7, RN-2, RN-14) contra Postgres real."""

import asyncio
from uuid import uuid4

import pytest

from moveeasy.application.errors import EmailAlreadyRegisteredError
from moveeasy.domain.user import Email
from moveeasy.infrastructure.persistence.repositories import (
    SqlRefreshTokenRepository,
    SqlUsageQuotaRepository,
    SqlUserRepository,
)
from tests.integration.conftest import NOW
from tests.integration.persistence.test_refresh_token_repository import make_token

pytestmark = pytest.mark.anyio


@pytest.fixture
def users(session_factory):
    return SqlUserRepository(session_factory)


async def test_add_and_get_roundtrip(users, make_user):
    user = make_user("Ana@Example.com")
    await users.add(user)
    assert await users.get_by_id(user.id) == user
    assert await users.get_by_email(Email("ANA@example.com")) == user


async def test_get_unknown_returns_none(users):
    assert await users.get_by_id(uuid4()) is None
    assert await users.get_by_email(Email("nadie@example.com")) is None


async def test_register_duplicate_email_case_insensitive(users, make_user):
    await users.add(make_user("ana@example.com"))
    with pytest.raises(EmailAlreadyRegisteredError):
        await users.add(make_user("ANA@Example.com"))


async def test_register_concurrent_same_email_one_wins_others_conflict(users, make_user):
    results = await asyncio.gather(
        *(users.add(make_user("carrera@example.com")) for _ in range(8)),
        return_exceptions=True,
    )
    ok = [r for r in results if not isinstance(r, Exception)]
    conflicts = [r for r in results if isinstance(r, EmailAlreadyRegisteredError)]
    assert len(ok) == 1 and len(conflicts) == 7  # ningún error inesperado (p. ej. un 500)


async def test_delete_removes_user_and_cascades(session_factory, users, make_user):
    tokens = SqlRefreshTokenRepository(session_factory)
    quota = SqlUsageQuotaRepository(session_factory)
    user, other = make_user(), make_user()
    await users.add(user)
    await users.add(other)
    await tokens.add(make_token(user.id, "h-user"))
    await tokens.add(make_token(other.id, "h-other"))
    await quota.reserve(user.id, "analysis", NOW.date(), limit=5)

    assert await users.delete(user.id) is True

    assert await users.get_by_id(user.id) is None
    assert await tokens.get_by_hash("h-user") is None
    assert await quota.used(user.id, "analysis", NOW.date()) == 0
    assert await tokens.get_by_hash("h-other") is not None  # el de otro usuario intacto
    assert await users.get_by_id(other.id) is not None


async def test_delete_unknown_returns_false(users):
    assert await users.delete(uuid4()) is False
