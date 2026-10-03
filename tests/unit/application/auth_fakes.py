"""Fakes de los puertos de autenticación (spec 03). Registran cada llamada."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from moveeasy.application.dto import AccessToken, ReservationOutcome
from moveeasy.application.errors import (
    EmailAlreadyRegisteredError,
    InvalidAccessTokenError,
    UserNotFoundError,
)
from moveeasy.application.ports import (
    Clock,
    IdGenerator,
    PasswordHasher,
    RefreshTokenRepository,
    TokenService,
    UsageQuotaRepository,
    UserRepository,
)
from moveeasy.domain.session import RefreshToken
from moveeasy.domain.user import Email, User

T0 = datetime(2026, 10, 5, 12, 0, tzinfo=UTC)


class FixedClock(Clock):
    def __init__(self, now: datetime = T0) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current

    def advance(self, **kwargs: float) -> None:
        self.current += timedelta(**kwargs)


class SequentialIds(IdGenerator):
    def __init__(self) -> None:
        self.n = 0

    def new_id(self) -> UUID:
        self.n += 1
        return UUID(int=self.n)


class FakePasswordHasher(PasswordHasher):
    """hash = 'h:' + contraseña. Cuenta verificaciones reales y ficticias."""

    def __init__(self) -> None:
        self.hash_calls = 0
        self.verify_calls = 0
        self.dummy_calls = 0

    async def hash(self, password: str) -> str:
        self.hash_calls += 1
        return f"h:{password}"

    async def verify(self, password: str, password_hash: str) -> bool:
        self.verify_calls += 1
        return password_hash == f"h:{password}"

    async def verify_dummy(self, password: str) -> None:
        self.dummy_calls += 1


class InMemoryUserRepository(UserRepository):
    def __init__(self) -> None:
        self.users: dict[UUID, User] = {}
        self.overrides: dict[UUID, int | None] = {}

    async def get_quota_override(self, user_id: UUID) -> int | None:
        return self.overrides.get(user_id)

    async def set_quota_override(self, user_id: UUID, value: int | None) -> int | None:
        if user_id not in self.users:
            raise UserNotFoundError("Usuario inexistente")
        previous = self.overrides.get(user_id)
        self.overrides[user_id] = value
        return previous

    async def add(self, user: User) -> None:
        if any(u.email == user.email for u in self.users.values()):
            raise EmailAlreadyRegisteredError("Email ya registrado")
        self.users[user.id] = user

    async def get_by_id(self, user_id: UUID) -> User | None:
        return self.users.get(user_id)

    async def get_by_email(self, email: Email) -> User | None:
        return next((u for u in self.users.values() if u.email == email), None)

    async def delete(self, user_id: UUID) -> bool:
        self.overrides.pop(user_id, None)
        return self.users.pop(user_id, None) is not None


class InMemoryRefreshTokenRepository(RefreshTokenRepository):
    def __init__(self) -> None:
        self.tokens: dict[str, RefreshToken] = {}

    async def add(self, token: RefreshToken) -> None:
        self.tokens[token.token_hash] = token

    async def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        return self.tokens.get(token_hash)

    async def consume(self, token_hash: str, now: datetime) -> RefreshToken | None:
        token = self.tokens.get(token_hash)
        if token is None or token.used_at or token.revoked_at or token.expires_at <= now:
            return None
        used = _replace(token, used_at=now)
        self.tokens[token_hash] = used
        return used

    async def rotate(
        self,
        token_hash: str,
        now: datetime,
        successor: Callable[[RefreshToken], RefreshToken],
    ) -> RefreshToken | None:
        old = await self.consume(token_hash, now)
        if old is not None:
            new = successor(old)
            self.tokens[new.token_hash] = new
        return old

    async def revoke_family(self, family_id: UUID, now: datetime) -> None:
        self._revoke(lambda t: t.family_id == family_id, now)

    async def revoke_all_for_user(self, user_id: UUID, now: datetime) -> None:
        self._revoke(lambda t: t.user_id == user_id, now)

    def _revoke(self, match: Callable[[RefreshToken], bool], now: datetime) -> None:
        for key, token in list(self.tokens.items()):
            if match(token) and token.revoked_at is None:
                self.tokens[key] = _replace(token, revoked_at=now)


def _replace(token: RefreshToken, **changes: datetime) -> RefreshToken:
    from dataclasses import replace

    return replace(token, **changes)


class InMemoryUsageQuotaRepository(UsageQuotaRepository):
    def __init__(self) -> None:
        self.counts: dict[tuple[UUID, str, date], int] = {}
        self.known_users: set[UUID] | None = None  # None = cualquier usuario existe
        self.global_counts: dict[tuple[str, date], int] = {}
        self.calls: list[str] = []  # trazas para comprobar qué se tocó

    async def reserve(self, user_id: UUID, kind: str, day: date, limit: int) -> int | None:
        if self.known_users is not None and user_id not in self.known_users:
            raise UserNotFoundError("Usuario inexistente")
        key = (user_id, kind, day)
        if limit <= 0 or self.counts.get(key, 0) >= limit:
            return None
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    async def release(self, user_id: UUID, kind: str, day: date) -> None:
        key = (user_id, kind, day)
        self.counts[key] = max(0, self.counts.get(key, 0) - 1)

    async def used(self, user_id: UUID, kind: str, day: date) -> int:
        return self.counts.get((user_id, kind, day), 0)

    async def reserve_with_global_cap(
        self, user_id: UUID, kind: str, day: date, user_limit: int, global_cap: int | None
    ) -> ReservationOutcome:
        self.calls.append("reserve")
        if user_limit <= 0:
            return ReservationOutcome.USER_EXHAUSTED
        if global_cap is not None and (
            global_cap <= 0 or self.global_counts.get((kind, day), 0) >= global_cap
        ):
            return ReservationOutcome.GLOBAL_EXHAUSTED
        if self.known_users is not None and user_id not in self.known_users:
            raise UserNotFoundError("Usuario inexistente")
        key = (user_id, kind, day)
        if self.counts.get(key, 0) >= user_limit:
            return ReservationOutcome.USER_EXHAUSTED
        self.counts[key] = self.counts.get(key, 0) + 1
        if global_cap is not None:
            self.global_counts[(kind, day)] = self.global_counts.get((kind, day), 0) + 1
        return ReservationOutcome.GRANTED

    async def release_with_global_cap(
        self, user_id: UUID, kind: str, day: date, *, release_global: bool
    ) -> None:
        self.calls.append("release")
        key = (user_id, kind, day)
        self.counts[key] = max(0, self.counts.get(key, 0) - 1)
        if release_global:
            self.global_counts[(kind, day)] = max(0, self.global_counts.get((kind, day), 0) - 1)

    async def global_used(self, kind: str, day: date) -> int:
        return self.global_counts.get((kind, day), 0)


class FakeTokenService(TokenService):
    """Access token = 'access:<uuid>'; refresh opacos secuenciales 'refresh-N'."""

    def __init__(self) -> None:
        self.n = 0

    def issue_access_token(self, user_id: UUID, now: datetime) -> AccessToken:
        return AccessToken(token=f"access:{user_id}", expires_in=900)

    def verify_access_token(self, token: str, now: datetime) -> UUID:
        if not token.startswith("access:"):
            raise InvalidAccessTokenError
        return UUID(token.removeprefix("access:"))

    def new_refresh_token(self) -> str:
        self.n += 1
        return f"refresh-{self.n}"
