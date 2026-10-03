"""RegisterUser (spec 03, RN-1, RN-2)."""

import pytest

from moveeasy.application.errors import EmailAlreadyRegisteredError
from moveeasy.application.register_user import RegisterUser
from moveeasy.domain.exceptions import InvalidEmailError, WeakPasswordError
from moveeasy.domain.user import Email
from tests.unit.application.auth_fakes import (
    T0,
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
def parts():
    users, hasher = InMemoryUserRepository(), FakePasswordHasher()
    return users, hasher, RegisterUser(users, hasher, FixedClock(), SequentialIds())


async def test_register_creates_active_user_with_hashed_password(parts):
    users, hasher, register = parts
    user = await register.execute("  Ana@Example.COM ", GOOD)

    assert user.email == Email("ana@example.com")
    assert user.is_active and user.created_at == T0 == user.updated_at
    assert user.password_hash == f"h:{GOOD}" and GOOD not in repr(user)
    assert users.users[user.id] == user and hasher.hash_calls == 1


async def test_register_duplicate_email_case_insensitive(parts):
    _, _, register = parts
    await register.execute("ana@example.com", GOOD)
    with pytest.raises(EmailAlreadyRegisteredError):
        await register.execute("ANA@EXAMPLE.COM", GOOD)


async def test_register_duplicate_does_not_spend_a_hash(parts):
    _, hasher, register = parts
    await register.execute("ana@example.com", GOOD)
    with pytest.raises(EmailAlreadyRegisteredError):
        await register.execute("ana@example.com", GOOD)
    assert hasher.hash_calls == 1  # el segundo no llega a Argon2


async def test_register_rejects_invalid_email_and_weak_password_without_hashing(parts):
    users, hasher, register = parts
    with pytest.raises(InvalidEmailError):
        await register.execute("no-es-un-email", GOOD)
    with pytest.raises(WeakPasswordError):
        await register.execute("ana@example.com", "corta")
    with pytest.raises(WeakPasswordError):
        await register.execute("ana@example.com", "ana@example.com")
    assert hasher.hash_calls == 0 and not users.users
