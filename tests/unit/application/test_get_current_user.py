"""GetCurrentUser (spec 03): token válido de un usuario borrado o inactivo -> no existe."""

from dataclasses import replace

import pytest

from moveeasy.application.errors import UserNotFoundError
from moveeasy.application.get_current_user import GetCurrentUser
from moveeasy.application.register_user import RegisterUser
from tests.unit.application.auth_fakes import (
    FakePasswordHasher,
    FixedClock,
    InMemoryUserRepository,
    SequentialIds,
)

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_returns_the_active_user_and_rejects_missing_or_inactive():
    users = InMemoryUserRepository()
    user = await RegisterUser(users, FakePasswordHasher(), FixedClock(), SequentialIds()).execute(
        "ana@example.com", "contraseña-larga-123"
    )
    use_case = GetCurrentUser(users)
    assert await use_case.execute(user.id) == user

    users.users[user.id] = replace(user, is_active=False)
    with pytest.raises(UserNotFoundError):
        await use_case.execute(user.id)
    await users.delete(user.id)
    with pytest.raises(UserNotFoundError):
        await use_case.execute(user.id)
