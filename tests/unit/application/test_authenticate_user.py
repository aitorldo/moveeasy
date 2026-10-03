"""AuthenticateUser (spec 03, RN-3): credenciales sin filtrar existencia."""

import pytest

from moveeasy.application.authenticate_user import AuthenticateUser
from moveeasy.application.errors import InvalidCredentialsError
from moveeasy.application.register_user import RegisterUser
from tests.unit.application.auth_fakes import (
    FakePasswordHasher,
    FixedClock,
    InMemoryUserRepository,
    SequentialIds,
)

pytestmark = pytest.mark.anyio
GOOD = "contraseña-larga-123"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def parts():
    users, hasher = InMemoryUserRepository(), FakePasswordHasher()
    user = await RegisterUser(users, hasher, FixedClock(), SequentialIds()).execute(
        "ana@example.com", GOOD
    )
    return users, hasher, AuthenticateUser(users, hasher), user


async def test_valid_credentials_return_the_user(parts):
    _, hasher, authenticate, user = parts
    assert await authenticate.execute(" ANA@example.com ", GOOD) == user
    assert hasher.verify_calls == 1 and hasher.dummy_calls == 0


async def test_wrong_password_is_rejected(parts):
    _, _, authenticate, _ = parts
    with pytest.raises(InvalidCredentialsError):
        await authenticate.execute("ana@example.com", "otra-contraseña-1")


async def test_authenticate_unknown_email_runs_dummy_verify(parts):
    _, hasher, authenticate, _ = parts
    with pytest.raises(InvalidCredentialsError):
        await authenticate.execute("nadie@example.com", GOOD)
    assert hasher.dummy_calls == 1 and hasher.verify_calls == 0  # mismo coste, misma respuesta


async def test_malformed_email_is_also_a_generic_failure_with_dummy_verify(parts):
    _, hasher, authenticate, _ = parts
    with pytest.raises(InvalidCredentialsError):
        await authenticate.execute("no-es-un-email", GOOD)
    assert hasher.dummy_calls == 1


async def test_inactive_user_is_rejected_like_wrong_credentials(parts):
    from dataclasses import replace

    users, hasher, authenticate, user = parts
    users.users[user.id] = replace(user, is_active=False)
    with pytest.raises(InvalidCredentialsError):
        await authenticate.execute("ana@example.com", GOOD)
    assert hasher.verify_calls + hasher.dummy_calls == 1  # no se salta el hash: sin canal lateral


async def test_error_does_not_reveal_which_part_failed(parts):
    _, _, authenticate, _ = parts
    messages = set()
    for email, pw in (("ana@example.com", "mala-contraseña-1"), ("x@example.com", GOOD)):
        with pytest.raises(InvalidCredentialsError) as info:
            await authenticate.execute(email, pw)
        messages.add(str(info.value))
    assert len(messages) == 1
