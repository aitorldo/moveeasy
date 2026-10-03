"""DeleteAccount (spec 03, RN-14): exige la contraseña actual."""

from dataclasses import replace
from datetime import timedelta

import pytest

from moveeasy.application.delete_account import DeleteAccount
from moveeasy.application.errors import UserNotFoundError, WrongPasswordError
from moveeasy.application.register_user import RegisterUser
from moveeasy.application.session_service import SessionIssuer
from tests.unit.application.auth_fakes import (
    FakePasswordHasher,
    FakeTokenService,
    FixedClock,
    InMemoryRefreshTokenRepository,
    InMemoryUserRepository,
    SequentialIds,
)

pytestmark = pytest.mark.anyio
GOOD = "contraseña-larga-123"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def world():
    users, hasher = InMemoryUserRepository(), FakePasswordHasher()
    tokens, clock, ids = InMemoryRefreshTokenRepository(), FixedClock(), SequentialIds()
    user = await RegisterUser(users, hasher, clock, ids).execute("ana@example.com", GOOD)
    issuer = SessionIssuer(tokens, FakeTokenService(), clock, ids, timedelta(days=7))
    await issuer.start(user.id)
    return users, tokens, hasher, user, DeleteAccount(users, tokens, hasher, clock)


async def test_delete_account_with_the_right_password_removes_user_and_revokes_sessions(world):
    users, tokens, _, user, use_case = world
    await use_case.execute(user.id, GOOD)
    assert await users.get_by_id(user.id) is None
    assert all(t.revoked_at for t in tokens.tokens.values())  # y en BD caen en cascada


async def test_delete_account_with_a_wrong_password_deletes_nothing(world):
    users, tokens, _, user, use_case = world
    with pytest.raises(WrongPasswordError):
        await use_case.execute(user.id, "otra-contraseña-123")
    assert await users.get_by_id(user.id) == user
    assert not any(t.revoked_at for t in tokens.tokens.values())


async def test_delete_account_of_a_missing_or_inactive_user_is_user_not_found(world):
    users, _, hasher, user, use_case = world
    users.users[user.id] = replace(user, is_active=False)
    with pytest.raises(UserNotFoundError):
        await use_case.execute(user.id, GOOD)
    await users.delete(user.id)
    with pytest.raises(UserNotFoundError):
        await use_case.execute(user.id, GOOD)
    assert hasher.verify_calls == 0  # sin usuario no se gasta un hash
