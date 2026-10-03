"""Repositorios SQLAlchemy. Cada operación es una transacción corta y atómica: la atomicidad
(consumo de refresh, reserva de cuota, índice único del email) la decide Postgres, no el código."""

import asyncio
import functools
import logging
from collections.abc import Callable
from datetime import date, datetime
from typing import Any, TypeVar
from uuid import UUID

import asyncpg
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from moveeasy.application.dto import ReservationOutcome
from moveeasy.application.errors import (
    EmailAlreadyRegisteredError,
    StorageUnavailableError,
    UserNotFoundError,
)
from moveeasy.application.ports import RefreshTokenRepository, UsageQuotaRepository, UserRepository
from moveeasy.domain.session import RefreshToken
from moveeasy.domain.user import Email, User
from moveeasy.infrastructure.persistence.models import (
    GlobalUsageCounterModel,
    RefreshTokenModel,
    UsageCounterModel,
    UserModel,
)

SessionFactory = async_sessionmaker[AsyncSession]
logger = logging.getLogger("moveeasy.persistence")
C = TypeVar("C", bound=type)

_UNIQUE_VIOLATION = "23505"
_FOREIGN_KEY_VIOLATION = "23503"


def _translate_db_errors(cls: C) -> C:
    """Todo fallo de conexión o de BD sale como `StorageUnavailableError` (503 sin detalles).

    Solo se registra el tipo del error: el mensaje puede llevar host, usuario o datos. Los
    `IntegrityError` no se tocan: cada método decide si son un caso conocido (email duplicado,
    FK) y, si no lo son, acaban en un 500 genérico.
    """

    def wrap(method: Any) -> Any:
        @functools.wraps(method)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return await method(*args, **kwargs)
            except IntegrityError:
                raise
            except (TimeoutError, SQLAlchemyError, OSError, asyncpg.PostgresError) as exc:
                logger.warning("storage_unavailable reason=%s", type(exc).__name__)
                raise StorageUnavailableError from None

        return wrapper

    for name, value in list(vars(cls).items()):
        if asyncio.iscoroutinefunction(value) and not name.startswith("_"):
            setattr(cls, name, wrap(value))
    return cls


def _sqlstate(exc: IntegrityError) -> str | None:
    return getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)


def _to_user(row: UserModel) -> User:
    return User(
        id=row.id,
        email=Email(row.email),
        password_hash=row.password_hash,
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _to_token(row: RefreshTokenModel) -> RefreshToken:
    return RefreshToken(
        id=row.id,
        user_id=row.user_id,
        family_id=row.family_id,
        token_hash=row.token_hash,
        expires_at=row.expires_at,
        used_at=row.used_at,
        revoked_at=row.revoked_at,
        created_at=row.created_at,
    )


@_translate_db_errors
class SqlUserRepository(UserRepository):
    def __init__(self, session_factory: SessionFactory) -> None:
        self._sessions = session_factory

    async def add(self, user: User) -> None:
        row = UserModel(
            id=user.id,
            email=user.email.value,
            password_hash=user.password_hash,
            is_active=user.is_active,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )
        try:
            async with self._sessions() as session, session.begin():
                session.add(row)
        except IntegrityError as exc:
            if _sqlstate(exc) == _UNIQUE_VIOLATION:
                raise EmailAlreadyRegisteredError("Email ya registrado") from None
            raise

    async def get_by_id(self, user_id: UUID) -> User | None:
        async with self._sessions() as session:
            row = await session.get(UserModel, user_id)
            return _to_user(row) if row else None

    async def get_by_email(self, email: Email) -> User | None:
        async with self._sessions() as session:
            row = (
                await session.execute(select(UserModel).where(UserModel.email == email.value))
            ).scalar_one_or_none()
            return _to_user(row) if row else None

    async def get_quota_override(self, user_id: UUID) -> int | None:
        async with self._sessions() as session:
            return (
                await session.execute(
                    select(UserModel.analysis_quota_override).where(UserModel.id == user_id)
                )
            ).scalar_one_or_none()

    async def set_quota_override(self, user_id: UUID, value: int | None) -> int | None:
        async with self._sessions() as session, session.begin():
            # FOR UPDATE: dos cambios simultáneos se serializan y cada uno ve como "anterior" el
            # valor que dejó el otro (el último gana y ambos quedan auditables con datos reales).
            row = (
                await session.execute(
                    select(UserModel).where(UserModel.id == user_id).with_for_update()
                )
            ).scalar_one_or_none()
            if row is None:
                raise UserNotFoundError("Usuario inexistente")
            previous = row.analysis_quota_override
            row.analysis_quota_override = value
            return previous

    async def delete(self, user_id: UUID) -> bool:
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                delete(UserModel).where(UserModel.id == user_id).returning(UserModel.id)
            )
            return result.first() is not None


@_translate_db_errors
class SqlRefreshTokenRepository(RefreshTokenRepository):
    def __init__(self, session_factory: SessionFactory) -> None:
        self._sessions = session_factory

    async def add(self, token: RefreshToken) -> None:
        async with self._sessions() as session, session.begin():
            session.add(
                RefreshTokenModel(
                    id=token.id,
                    user_id=token.user_id,
                    family_id=token.family_id,
                    token_hash=token.token_hash,
                    expires_at=token.expires_at,
                    used_at=token.used_at,
                    revoked_at=token.revoked_at,
                    created_at=token.created_at,
                )
            )

    async def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        async with self._sessions() as session:
            row = (
                await session.execute(
                    select(RefreshTokenModel).where(RefreshTokenModel.token_hash == token_hash)
                )
            ).scalar_one_or_none()
            return _to_token(row) if row else None

    @staticmethod
    def _consume_stmt(token_hash: str, now: datetime) -> Any:
        # Un solo UPDATE condicional: de N consumos concurrentes, Postgres deja pasar uno.
        return (
            update(RefreshTokenModel)
            .where(
                RefreshTokenModel.token_hash == token_hash,
                RefreshTokenModel.used_at.is_(None),
                RefreshTokenModel.revoked_at.is_(None),
                RefreshTokenModel.expires_at > now,
            )
            .values(used_at=now)
            .returning(RefreshTokenModel)
        )

    async def consume(self, token_hash: str, now: datetime) -> RefreshToken | None:
        async with self._sessions() as session, session.begin():
            row = (await session.execute(self._consume_stmt(token_hash, now))).scalar_one_or_none()
            return _to_token(row) if row else None

    async def rotate(
        self,
        token_hash: str,
        now: datetime,
        successor: Callable[[RefreshToken], RefreshToken],
    ) -> RefreshToken | None:
        async with self._sessions() as session, session.begin():
            row = (await session.execute(self._consume_stmt(token_hash, now))).scalar_one_or_none()
            if row is None:
                return None
            consumed = _to_token(row)
            new = successor(consumed)
            session.add(
                RefreshTokenModel(
                    id=new.id,
                    user_id=new.user_id,
                    family_id=new.family_id,
                    token_hash=new.token_hash,
                    expires_at=new.expires_at,
                    used_at=new.used_at,
                    revoked_at=new.revoked_at,
                    created_at=new.created_at,
                )
            )
            return consumed

    async def revoke_family(self, family_id: UUID, now: datetime) -> None:
        await self._revoke(RefreshTokenModel.family_id == family_id, now)

    async def revoke_all_for_user(self, user_id: UUID, now: datetime) -> None:
        await self._revoke(RefreshTokenModel.user_id == user_id, now)

    async def _revoke(self, condition: Any, now: datetime) -> None:
        async with self._sessions() as session, session.begin():
            await session.execute(
                update(RefreshTokenModel)
                .where(condition, RefreshTokenModel.revoked_at.is_(None))
                .values(revoked_at=now)
            )


@_translate_db_errors
class SqlUsageQuotaRepository(UsageQuotaRepository):
    def __init__(self, session_factory: SessionFactory) -> None:
        self._sessions = session_factory

    async def reserve(self, user_id: UUID, kind: str, day: date, limit: int) -> int | None:
        if limit <= 0:
            return None
        # INSERT ... ON CONFLICT DO UPDATE ... WHERE count < límite RETURNING: atómico, sin
        # lectura previa; si el contador ya está en el límite no devuelve fila (RN-17).
        stmt = (
            pg_insert(UsageCounterModel)
            .values(user_id=user_id, usage_date=day, kind=kind, count=1)
            .on_conflict_do_update(
                index_elements=["user_id", "usage_date", "kind"],
                set_={"count": UsageCounterModel.count + 1},
                where=UsageCounterModel.count < limit,
            )
            .returning(UsageCounterModel.count)
        )
        try:
            async with self._sessions() as session, session.begin():
                return (await session.execute(stmt)).scalar_one_or_none()
        except IntegrityError as exc:
            if _sqlstate(exc) == _FOREIGN_KEY_VIOLATION:
                raise UserNotFoundError("Usuario inexistente") from None
            raise

    async def release(self, user_id: UUID, kind: str, day: date) -> None:
        async with self._sessions() as session, session.begin():
            await session.execute(
                update(UsageCounterModel)
                .where(
                    UsageCounterModel.user_id == user_id,
                    UsageCounterModel.usage_date == day,
                    UsageCounterModel.kind == kind,
                )
                .values(count=func.greatest(UsageCounterModel.count - 1, 0))
            )

    async def used(self, user_id: UUID, kind: str, day: date) -> int:
        async with self._sessions() as session:
            value = (
                await session.execute(
                    select(UsageCounterModel.count).where(
                        UsageCounterModel.user_id == user_id,
                        UsageCounterModel.usage_date == day,
                        UsageCounterModel.kind == kind,
                    )
                )
            ).scalar_one_or_none()
            return int(value or 0)

    async def reserve_with_global_cap(
        self, user_id: UUID, kind: str, day: date, user_limit: int, global_cap: int | None
    ) -> ReservationOutcome:
        # El INSERT ... ON CONFLICT no evalúa el WHERE cuando INSERTA (primer uso del día): con un
        # límite 0 reservaría igualmente una unidad. Por eso 0 se corta aquí, antes de la BD.
        if user_limit <= 0:
            return ReservationOutcome.USER_EXHAUSTED
        if global_cap is not None and global_cap <= 0:
            return ReservationOutcome.GLOBAL_EXHAUSTED
        try:
            async with self._sessions() as session, session.begin():
                # Orden fijo (global y luego usuario), el mismo que en `release_with_global_cap`:
                # sin ciclos de bloqueo posibles entre transacciones concurrentes.
                if global_cap is not None:
                    granted = (
                        await session.execute(_reserve_global(kind, day, global_cap))
                    ).scalar_one_or_none()
                    if granted is None:
                        return ReservationOutcome.GLOBAL_EXHAUSTED
                granted = (
                    await session.execute(_reserve_user(user_id, kind, day, user_limit))
                ).scalar_one_or_none()
                if granted is None:
                    raise _RollBack  # deshace la unidad global ya reservada
                return ReservationOutcome.GRANTED
        except _RollBack:
            return ReservationOutcome.USER_EXHAUSTED
        except IntegrityError as exc:
            if _sqlstate(exc) == _FOREIGN_KEY_VIOLATION:  # la transacción (y el global) se revierte
                raise UserNotFoundError("Usuario inexistente") from None
            raise

    async def release_with_global_cap(
        self, user_id: UUID, kind: str, day: date, *, release_global: bool
    ) -> None:
        async with self._sessions() as session, session.begin():
            if release_global:
                await session.execute(
                    update(GlobalUsageCounterModel)
                    .where(
                        GlobalUsageCounterModel.usage_date == day,
                        GlobalUsageCounterModel.kind == kind,
                    )
                    .values(count=func.greatest(GlobalUsageCounterModel.count - 1, 0))
                )
            # Si el usuario se borró, el UPDATE no afecta a ninguna fila: no es un error.
            await session.execute(
                update(UsageCounterModel)
                .where(
                    UsageCounterModel.user_id == user_id,
                    UsageCounterModel.usage_date == day,
                    UsageCounterModel.kind == kind,
                )
                .values(count=func.greatest(UsageCounterModel.count - 1, 0))
            )

    async def global_used(self, kind: str, day: date) -> int:
        async with self._sessions() as session:
            value = (
                await session.execute(
                    select(GlobalUsageCounterModel.count).where(
                        GlobalUsageCounterModel.usage_date == day,
                        GlobalUsageCounterModel.kind == kind,
                    )
                )
            ).scalar_one_or_none()
            return int(value or 0)


class _RollBack(Exception):
    """Interna: aborta la transacción de `reserve_with_global_cap` sin confirmar nada."""


def _reserve_global(kind: str, day: date, cap: int) -> Any:
    return (
        pg_insert(GlobalUsageCounterModel)
        .values(usage_date=day, kind=kind, count=1)
        .on_conflict_do_update(
            index_elements=["usage_date", "kind"],
            set_={"count": GlobalUsageCounterModel.count + 1},
            where=GlobalUsageCounterModel.count < cap,
        )
        .returning(GlobalUsageCounterModel.count)
    )


def _reserve_user(user_id: UUID, kind: str, day: date, limit: int) -> Any:
    return (
        pg_insert(UsageCounterModel)
        .values(user_id=user_id, usage_date=day, kind=kind, count=1)
        .on_conflict_do_update(
            index_elements=["user_id", "usage_date", "kind"],
            set_={"count": UsageCounterModel.count + 1},
            where=UsageCounterModel.count < limit,
        )
        .returning(UsageCounterModel.count)
    )
