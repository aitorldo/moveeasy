"""Argon2PasswordHasher (spec 03, RN-1, RN-3)."""

import pytest

from moveeasy.infrastructure.security.argon2_hasher import Argon2PasswordHasher

pytestmark = pytest.mark.anyio
# Parámetros mínimos solo para que el test sea rápido (spec 03 §8: ARGON2_* reducibles para tests)
FAST = {"time_cost": 1, "memory_cost_kib": 8, "parallelism": 1}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def hasher() -> Argon2PasswordHasher:
    return Argon2PasswordHasher(**FAST)


async def test_argon2_hash_and_verify_roundtrip(hasher):
    hashed = await hasher.hash("contraseña-larga-123")
    assert hashed.startswith("$argon2id$")
    assert "contraseña-larga-123" not in hashed
    assert await hasher.verify("contraseña-larga-123", hashed) is True
    assert await hasher.verify("otra-contraseña-123", hashed) is False


async def test_same_password_gets_different_salts(hasher):
    assert await hasher.hash("contraseña-larga-123") != await hasher.hash("contraseña-larga-123")


async def test_verify_never_raises_on_garbage_hashes(hasher):
    for bad in ("", "no-es-un-hash", "$argon2id$v=19$m=1,t=1,p=1$xx$yy"):
        assert await hasher.verify("contraseña-larga-123", bad) is False


async def test_verify_uses_the_parameters_stored_in_the_hash():
    old = Argon2PasswordHasher(time_cost=1, memory_cost_kib=8, parallelism=1)
    new = Argon2PasswordHasher(time_cost=2, memory_cost_kib=16, parallelism=1)
    hashed = await old.hash("contraseña-larga-123")
    assert await new.verify("contraseña-larga-123", hashed) is True  # tras cambiar la config


async def test_dummy_verify_does_real_work_and_never_raises(hasher):
    calls = []

    class Spy:
        def __init__(self, inner):
            self.inner = inner

        def verify(self, hash_, password):
            calls.append(hash_)
            return self.inner.verify(hash_, password)

    hasher._ph = Spy(hasher._ph)  # noqa: SLF001 - se espía el coste real
    assert await hasher.verify_dummy("lo-que-sea-123456") is None
    assert len(calls) == 1 and calls[0].startswith("$argon2id$")  # una verificación completa
