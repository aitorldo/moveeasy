"""LoginUser, RefreshSession y Logout (spec 03, RN-5, RN-6, CA-4)."""

import asyncio
import hashlib
from dataclasses import replace
from datetime import timedelta

import pytest

from moveeasy.application.authenticate_user import AuthenticateUser
from moveeasy.application.errors import InvalidCredentialsError, InvalidRefreshTokenError
from moveeasy.application.login_user import LoginUser
from moveeasy.application.logout import Logout
from moveeasy.application.refresh_session import RefreshSession
from moveeasy.application.register_user import RegisterUser
from moveeasy.application.session_service import SessionIssuer, hash_refresh_token
from tests.unit.application.auth_fakes import (
    T0,
    FakePasswordHasher,
    FakeTokenService,
    FixedClock,
    InMemoryRefreshTokenRepository,
    InMemoryUserRepository,
    SequentialIds,
)

pytestmark = pytest.mark.anyio
GOOD = "contraseña-larga-123"
TTL = timedelta(days=7)


@pytest.fixture
def anyio_backend():
    return "asyncio"


class World:
    def __init__(self) -> None:
        self.users = InMemoryUserRepository()
        self.tokens = InMemoryRefreshTokenRepository()
        self.hasher = FakePasswordHasher()
        self.clock = FixedClock()
        self.ids = SequentialIds()
        self.token_service = FakeTokenService()
        issuer = SessionIssuer(self.tokens, self.token_service, self.clock, self.ids, TTL)
        self.register = RegisterUser(self.users, self.hasher, self.clock, self.ids)
        self.login = LoginUser(AuthenticateUser(self.users, self.hasher), issuer)
        self.refresh = RefreshSession(self.users, self.tokens, issuer, self.clock)
        self.logout = Logout(self.tokens, self.clock)


@pytest.fixture
async def w() -> World:
    world = World()
    world.user = await world.register.execute("ana@example.com", GOOD)
    return world


def alive(w: World) -> list:
    return [t for t in w.tokens.tokens.values() if not t.used_at and not t.revoked_at]


async def test_login_issues_access_and_a_refresh_stored_only_as_sha256(w):
    session = await w.login.execute("ana@example.com", GOOD)

    assert session.access_token.token == f"access:{w.user.id}"
    assert session.refresh_token == "refresh-1"  # noqa: S105
    assert session.refresh_expires_at == T0 + TTL
    stored = w.tokens.tokens[hashlib.sha256(b"refresh-1").hexdigest()]
    assert stored.user_id == w.user.id and stored.used_at is None
    assert "refresh-1" not in {t.token_hash for t in w.tokens.tokens.values()}  # nunca en claro
    assert hash_refresh_token("refresh-1") == stored.token_hash


async def test_login_with_bad_credentials_issues_nothing(w):
    with pytest.raises(InvalidCredentialsError):
        await w.login.execute("ana@example.com", "otra-contraseña-1")
    assert w.tokens.tokens == {}


async def test_each_login_starts_its_own_family(w):
    await w.login.execute("ana@example.com", GOOD)
    await w.login.execute("ana@example.com", GOOD)
    assert len({t.family_id for t in w.tokens.tokens.values()}) == 2


async def test_refresh_rotation_marks_previous_as_used(w):
    first = await w.login.execute("ana@example.com", GOOD)
    w.clock.advance(minutes=20)

    second = await w.refresh.execute(first.refresh_token)

    assert second.refresh_token != first.refresh_token
    assert second.access_token.token == f"access:{w.user.id}"
    old = w.tokens.tokens[hash_refresh_token(first.refresh_token)]
    new = w.tokens.tokens[hash_refresh_token(second.refresh_token)]
    assert old.used_at == w.clock.now() and new.used_at is None
    assert old.family_id == new.family_id  # misma familia
    assert new.expires_at == w.clock.now() + TTL
    assert len(alive(w)) == 1


async def test_refresh_chain_keeps_working(w):
    session = await w.login.execute("ana@example.com", GOOD)
    for _ in range(3):
        session = await w.refresh.execute(session.refresh_token)
    assert len(alive(w)) == 1


async def test_refresh_reuse_revokes_family(w):
    first = await w.login.execute("ana@example.com", GOOD)
    second = await w.refresh.execute(first.refresh_token)

    with pytest.raises(InvalidRefreshTokenError) as reuse:
        await w.refresh.execute(first.refresh_token)  # el ya usado: posible robo

    assert reuse.value.reused is True and reuse.value.user_id == w.user.id
    assert alive(w) == []  # toda la familia revocada
    with pytest.raises(
        InvalidRefreshTokenError
    ):  # incluso el legítimo, hay que volver a hacer login
        await w.refresh.execute(second.refresh_token)


async def test_reuse_only_revokes_that_family(w):
    a = await w.login.execute("ana@example.com", GOOD)
    b = await w.login.execute("ana@example.com", GOOD)  # otra sesión (otro dispositivo)
    a2 = await w.refresh.execute(a.refresh_token)
    with pytest.raises(InvalidRefreshTokenError):
        await w.refresh.execute(a.refresh_token)
    assert a2 is not None
    await w.refresh.execute(b.refresh_token)  # la otra familia sigue viva


async def test_concurrent_refresh_with_same_token_only_one_succeeds(w):
    session = await w.login.execute("ana@example.com", GOOD)
    results = await asyncio.gather(
        *(w.refresh.execute(session.refresh_token) for _ in range(5)), return_exceptions=True
    )
    assert sum(not isinstance(r, Exception) for r in results) == 1
    assert all(isinstance(r, InvalidRefreshTokenError) for r in results if isinstance(r, Exception))
    assert alive(w) == []  # RN-5/RN-18: la familia queda revocada, también el token del ganador


async def test_expired_refresh_is_rejected_without_flagging_reuse(w):
    session = await w.login.execute("ana@example.com", GOOD)
    w.clock.advance(days=7, seconds=1)
    with pytest.raises(InvalidRefreshTokenError) as info:
        await w.refresh.execute(session.refresh_token)
    assert info.value.reused is False


@pytest.mark.parametrize("raw", ["", "no-existe", "x" * 10_000])
async def test_unknown_refresh_is_rejected(w, raw):
    with pytest.raises(InvalidRefreshTokenError) as info:
        await w.refresh.execute(raw)
    assert info.value.reused is False and info.value.user_id is None


async def test_refresh_after_logout_is_rejected(w):
    session = await w.login.execute("ana@example.com", GOOD)
    await w.logout.execute(session.refresh_token)
    with pytest.raises(InvalidRefreshTokenError):
        await w.refresh.execute(session.refresh_token)


async def test_inactive_user_cannot_refresh_and_loses_the_family(w):
    session = await w.login.execute("ana@example.com", GOOD)
    w.users.users[w.user.id] = replace(w.user, is_active=False)
    with pytest.raises(InvalidRefreshTokenError):
        await w.refresh.execute(session.refresh_token)
    assert alive(w) == []


async def test_refresh_of_deleted_user_is_rejected(w):
    session = await w.login.execute("ana@example.com", GOOD)
    await w.users.delete(w.user.id)
    with pytest.raises(InvalidRefreshTokenError):
        await w.refresh.execute(session.refresh_token)
    assert alive(w) == []


async def test_logout_revokes_the_whole_family_and_only_that_one(w):
    a = await w.login.execute("ana@example.com", GOOD)
    a2 = await w.refresh.execute(a.refresh_token)
    b = await w.login.execute("ana@example.com", GOOD)

    await w.logout.execute(a2.refresh_token)

    assert [t.token_hash for t in alive(w)] == [hash_refresh_token(b.refresh_token)]


@pytest.mark.parametrize("raw", [None, "", "desconocido", "x" * 10_000])
async def test_logout_is_idempotent_and_never_fails(w, raw):
    session = await w.login.execute("ana@example.com", GOOD)
    await w.logout.execute(raw)
    await w.logout.execute(session.refresh_token)
    await w.logout.execute(session.refresh_token)  # otra vez: sin error
