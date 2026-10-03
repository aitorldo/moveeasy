"""Repositorios para dev sin DATABASE_URL (p. ej. tests de la API que no usan la BD): toda
operación falla como una BD caída, así los endpoints de auth responden 503 en vez de romperse."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from moveeasy.application.errors import StorageUnavailableError
from moveeasy.application.ports import RefreshTokenRepository, UsageQuotaRepository, UserRepository


async def _down(*args: Any, **kwargs: Any) -> Any:
    raise StorageUnavailableError


class UnavailableUserRepository(UserRepository):
    async def add(self, user: Any) -> None:
        await _down()

    async def get_by_id(self, user_id: UUID) -> Any:
        await _down()

    async def get_by_email(self, email: Any) -> Any:
        await _down()

    async def delete(self, user_id: UUID) -> bool:
        await _down()
        return False


class UnavailableRefreshTokenRepository(RefreshTokenRepository):
    async def add(self, token: Any) -> None:
        await _down()

    async def get_by_hash(self, token_hash: str) -> Any:
        await _down()

    async def consume(self, token_hash: str, now: datetime) -> Any:
        await _down()

    async def rotate(self, token_hash: str, now: datetime, successor: Any) -> Any:
        await _down()

    async def revoke_family(self, family_id: UUID, now: datetime) -> None:
        await _down()

    async def revoke_all_for_user(self, user_id: UUID, now: datetime) -> None:
        await _down()


class UnavailableUsageQuotaRepository(UsageQuotaRepository):
    async def reserve(self, user_id: UUID, kind: str, day: date, limit: int) -> Any:
        await _down()

    async def release(self, user_id: UUID, kind: str, day: date) -> None:
        await _down()

    async def used(self, user_id: UUID, kind: str, day: date) -> int:
        await _down()
        return 0
