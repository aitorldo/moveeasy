"""SqlRefreshTokenRepository (spec 03 §7, RN-5): consumo atómico y revocación de familias."""

import asyncio
from datetime import timedelta
from uuid import UUID, uuid4

import pytest

from moveeasy.domain.session import RefreshToken
from moveeasy.infrastructure.persistence.repositories import (
    SqlRefreshTokenRepository,
    SqlUserRepository,
)
from tests.integration.conftest import NOW

pytestmark = pytest.mark.anyio


def make_token(
    user_id: UUID, token_hash: str, family_id: UUID | None = None, ttl_days: int = 7
) -> RefreshToken:
    return RefreshToken(
        id=uuid4(),
        user_id=user_id,
        family_id=family_id or uuid4(),
        token_hash=token_hash,
        expires_at=NOW + timedelta(days=ttl_days),
        used_at=None,
        revoked_at=None,
        created_at=NOW,
    )


@pytest.fixture
async def setup(session_factory, make_user):
    users = SqlUserRepository(session_factory)
    user = make_user()
    await users.add(user)
    return SqlRefreshTokenRepository(session_factory), user


async def test_consume_marks_token_as_used_once(setup):
    tokens, user = setup
    await tokens.add(make_token(user.id, "h1"))

    first = await tokens.consume("h1", NOW)
    second = await tokens.consume("h1", NOW)

    assert first is not None and first.user_id == user.id
    assert second is None
    stored = await tokens.get_by_hash("h1")
    assert stored is not None and stored.used_at == NOW


async def test_consume_rejects_expired_revoked_and_unknown(setup):
    tokens, user = setup
    fam = uuid4()
    await tokens.add(make_token(user.id, "expired", ttl_days=-1))
    await tokens.add(make_token(user.id, "revoked", family_id=fam))
    await tokens.revoke_family(fam, NOW)

    assert await tokens.consume("expired", NOW) is None
    assert await tokens.consume("revoked", NOW) is None
    assert await tokens.consume("unknown", NOW) is None


async def test_concurrent_consume_only_one_succeeds(setup):
    tokens, user = setup
    await tokens.add(make_token(user.id, "race"))
    results = await asyncio.gather(*(tokens.consume("race", NOW) for _ in range(10)))
    assert sum(r is not None for r in results) == 1


async def test_revoke_family_affects_only_that_family(setup):
    tokens, user = setup
    fam_a, fam_b = uuid4(), uuid4()
    await tokens.add(make_token(user.id, "a1", family_id=fam_a))
    await tokens.add(make_token(user.id, "a2", family_id=fam_a))
    await tokens.add(make_token(user.id, "b1", family_id=fam_b))

    await tokens.revoke_family(fam_a, NOW)

    assert (await tokens.get_by_hash("a1")).revoked_at == NOW
    assert (await tokens.get_by_hash("a2")).revoked_at == NOW
    assert (await tokens.get_by_hash("b1")).revoked_at is None


async def test_revoke_all_for_user_leaves_other_users_alone(session_factory, setup, make_user):
    tokens, user = setup
    other = make_user()
    await SqlUserRepository(session_factory).add(other)
    await tokens.add(make_token(user.id, "mine"))
    await tokens.add(make_token(other.id, "theirs"))

    await tokens.revoke_all_for_user(user.id, NOW)

    assert (await tokens.get_by_hash("mine")).revoked_at == NOW
    assert (await tokens.get_by_hash("theirs")).revoked_at is None


async def test_revocation_keeps_first_timestamp(setup):
    tokens, user = setup
    fam = uuid4()
    await tokens.add(make_token(user.id, "x", family_id=fam))
    await tokens.revoke_family(fam, NOW)
    await tokens.revoke_family(fam, NOW + timedelta(hours=1))
    assert (await tokens.get_by_hash("x")).revoked_at == NOW


def successor_of(new_hash: str):
    return lambda old: make_token(old.user_id, new_hash, family_id=old.family_id)


async def test_rotate_consumes_and_inserts_successor_in_the_same_family(setup):
    tokens, user = setup
    old = make_token(user.id, "old")
    await tokens.add(old)

    consumed = await tokens.rotate("old", NOW, successor_of("new"))

    assert consumed is not None and consumed.family_id == old.family_id
    assert (await tokens.get_by_hash("old")).used_at == NOW
    new = await tokens.get_by_hash("new")
    assert new is not None and new.family_id == old.family_id and new.used_at is None


async def test_rotate_inserts_nothing_when_the_token_is_not_valid(setup):
    tokens, user = setup
    await tokens.add(make_token(user.id, "expired", ttl_days=-1))
    assert await tokens.rotate("expired", NOW, successor_of("n1")) is None
    assert await tokens.rotate("unknown", NOW, successor_of("n2")) is None
    assert await tokens.get_by_hash("n1") is None and await tokens.get_by_hash("n2") is None


async def test_concurrent_rotate_only_one_wins_and_creates_one_successor(setup):
    tokens, user = setup
    await tokens.add(make_token(user.id, "race"))
    results = await asyncio.gather(
        *(tokens.rotate("race", NOW, successor_of(f"succ-{i}")) for i in range(10))
    )
    assert sum(r is not None for r in results) == 1
    created = [await tokens.get_by_hash(f"succ-{i}") for i in range(10)]
    assert sum(t is not None for t in created) == 1  # un solo sucesor
