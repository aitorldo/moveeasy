"""Repositorios SQLAlchemy. Cada operación es una transacción corta y atómica: la atomicidad
(consumo de refresh, reserva de cuota, índice único del email) la decide Postgres, no el código."""

import asyncio
import functools
import logging
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, TypeVar
from uuid import UUID

import asyncpg
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from moveeasy.application.dto import ImportOutcome, ReservationOutcome, RoomSummary
from moveeasy.application.errors import (
    EmailAlreadyRegisteredError,
    ResourceLimitReachedError,
    StorageUnavailableError,
    UserNotFoundError,
)
from moveeasy.application.ports import (
    ItemRepository,
    MoveRepository,
    RefreshTokenRepository,
    RoomRepository,
    UsageQuotaRepository,
    UserRepository,
)
from moveeasy.domain.budget import Elevator, ScenarioId
from moveeasy.domain.enums import (
    ImportMode,
    ItemCategory,
    ItemSource,
    ItemStatus,
    RoomType,
    VolumeSource,
)
from moveeasy.domain.inventory import Dimensions, Move, Quantity, Room, RoomItem
from moveeasy.domain.move_profile import Place, ProfileFields
from moveeasy.domain.planner import MovingMode
from moveeasy.domain.session import RefreshToken
from moveeasy.domain.user import Email, User
from moveeasy.infrastructure.persistence.models import (
    GlobalUsageCounterModel,
    MoveModel,
    RefreshTokenModel,
    RoomItemModel,
    RoomModel,
    UsageCounterModel,
    UserModel,
)

SessionFactory = async_sessionmaker[AsyncSession]


def _override_column(kind: str) -> Any:
    """Columna del override según el tipo de cuota (spec 03b y 07a); `kind` desconocido = error."""
    columns = {
        "analysis": UserModel.analysis_quota_override,
        "assistant": UserModel.assistant_quota_override,
    }
    if kind not in columns:
        raise ValueError("tipo de cuota desconocido")
    return columns[kind]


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

    async def get_quota_override(self, user_id: UUID, kind: str = "analysis") -> int | None:
        column = _override_column(kind)
        async with self._sessions() as session:
            return (
                await session.execute(select(column).where(UserModel.id == user_id))
            ).scalar_one_or_none()

    async def set_quota_override(
        self, user_id: UUID, value: int | None, kind: str = "analysis"
    ) -> int | None:
        attribute = _override_column(kind).key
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
            previous: int | None = getattr(row, attribute)
            setattr(row, attribute, value)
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


# --- Spec 06: inventario ------------------------------------------------------------------------
# Toda consulta lleva `owner_id` en el WHERE (RN-11). Las altas con límite se serializan POR
# USUARIO con un bloqueo asesor de transacción: dos peticiones simultáneas no pueden pasarse del
# límite, y el bloqueo (de transacción) es compatible con el pooler de Supabase.

_DIM_PLACES = Decimal("0.1")
_VOLUME_PLACES = Decimal("0.000001")


async def _lock_owner(session: AsyncSession, owner_id: UUID) -> None:
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"inventory:{owner_id}"},
    )


async def _count(session: AsyncSession, column: Any, *conditions: Any) -> int:
    return (await session.execute(select(func.count(column)).where(*conditions))).scalar_one()


def _to_move(row: MoveModel) -> Move:
    return Move(
        id=row.id,
        owner_id=row.owner_id,
        name=row.name,
        move_date=row.move_date,
        created_at=row.created_at,
        updated_at=row.updated_at,
        profile=_to_profile_fields(row),
    )


def _to_profile_fields(row: MoveModel) -> ProfileFields:
    def place(prefix: str) -> Place:
        elevator = getattr(row, f"{prefix}_elevator")
        return Place(
            municipality=getattr(row, f"{prefix}_municipality"),
            floor=getattr(row, f"{prefix}_floor"),
            elevator=None if elevator is None else Elevator(elevator),
        )

    return ProfileFields(
        origin=place("origin"),
        destination=place("destination"),
        chosen_scenario=None if row.chosen_scenario is None else ScenarioId(row.chosen_scenario),
        moving_mode=None if row.moving_mode is None else MovingMode(row.moving_mode),
    )


def _profile_values(fields: ProfileFields) -> dict[str, Any]:
    values: dict[str, Any] = {
        "chosen_scenario": fields.chosen_scenario.value if fields.chosen_scenario else None,
        "moving_mode": fields.moving_mode.value if fields.moving_mode else None,
    }
    for prefix, place in (("origin", fields.origin), ("destination", fields.destination)):
        values[f"{prefix}_municipality"] = place.municipality
        values[f"{prefix}_floor"] = place.floor
        values[f"{prefix}_elevator"] = place.elevator.value if place.elevator else None
    return values


def _to_room(row: RoomModel) -> Room:
    return Room(
        id=row.id,
        move_id=row.move_id,
        owner_id=row.owner_id,
        name=row.name,
        room_type=RoomType(row.room_type),
        position=row.position,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _to_item(row: RoomItemModel) -> RoomItem:
    dims = None
    if row.width_cm is not None and row.depth_cm is not None and row.height_cm is not None:
        dims = Dimensions(row.width_cm, row.depth_cm, row.height_cm)
    return RoomItem(
        id=row.id,
        room_id=row.room_id,
        owner_id=row.owner_id,
        catalog_key=row.catalog_key,
        name=row.name,
        category=ItemCategory(row.category),
        quantity=Quantity(row.quantity, row.approximate),
        unit_volume_m3=row.unit_volume_m3,
        volume_source=VolumeSource(row.volume_source),
        dimensions=dims,
        fragile=row.fragile,
        boxable=row.boxable,
        source=ItemSource(row.source),
        status=ItemStatus(row.status),
        notes=row.notes,
        catalog_snapshot_version=row.catalog_snapshot_version,
        user_edited=row.user_edited,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _volume(value: Decimal | None) -> Decimal | None:
    return None if value is None else value.quantize(_VOLUME_PLACES)


def _item_values(item: RoomItem) -> dict[str, Any]:
    """Campos EDITABLES de un objeto. `id`, `owner_id`, `room_id`, `source` y `created_at` no están:
    ni `save` puede cambiarlos (asignación masiva imposible también en la capa de datos)."""
    dims = item.dimensions
    return {
        "catalog_key": item.catalog_key,
        "name": item.name,
        "category": item.category.value,
        "quantity": item.quantity.value,
        "approximate": item.quantity.approximate,
        "unit_volume_m3": _volume(item.unit_volume_m3),
        "volume_source": item.volume_source.value,
        "width_cm": dims.width_cm.quantize(_DIM_PLACES) if dims else None,
        "depth_cm": dims.depth_cm.quantize(_DIM_PLACES) if dims else None,
        "height_cm": dims.height_cm.quantize(_DIM_PLACES) if dims else None,
        "fragile": item.fragile,
        "boxable": item.boxable,
        "status": item.status.value,
        "notes": item.notes,
        "catalog_snapshot_version": item.catalog_snapshot_version,
        "user_edited": item.user_edited,
        "updated_at": item.updated_at,
    }


def _new_item_row(item: RoomItem) -> RoomItemModel:
    return RoomItemModel(
        id=item.id,
        room_id=item.room_id,
        owner_id=item.owner_id,
        source=item.source.value,
        created_at=item.created_at,
        **_item_values(item),
    )


def _owner_must_exist(exc: IntegrityError) -> None:
    """Una FK rota en el alta solo puede ser el propietario (el padre se comprueba antes)."""
    if _sqlstate(exc) == _FOREIGN_KEY_VIOLATION:
        raise UserNotFoundError("Usuario inexistente") from None


@_translate_db_errors
class SqlMoveRepository(MoveRepository):
    def __init__(self, session_factory: SessionFactory) -> None:
        self._sessions = session_factory

    async def add_with_limit(self, move: Move, max_moves: int) -> None:
        try:
            async with self._sessions() as session, session.begin():
                await _lock_owner(session, move.owner_id)
                if await _count(session, MoveModel.id, MoveModel.owner_id == move.owner_id) >= (
                    max_moves
                ):
                    raise ResourceLimitReachedError("moves")
                session.add(
                    MoveModel(
                        id=move.id,
                        owner_id=move.owner_id,
                        name=move.name,
                        move_date=move.move_date,
                        created_at=move.created_at,
                        updated_at=move.updated_at,
                        **_profile_values(move.profile),
                    )
                )
        except IntegrityError as exc:
            _owner_must_exist(exc)
            raise

    async def list_by_owner(self, owner_id: UUID) -> list[Move]:
        async with self._sessions() as session:
            rows = (
                await session.execute(
                    select(MoveModel)
                    .where(MoveModel.owner_id == owner_id)
                    .order_by(MoveModel.created_at, MoveModel.id)
                )
            ).scalars()
            return [_to_move(r) for r in rows]

    async def get(self, owner_id: UUID, move_id: UUID) -> Move | None:
        async with self._sessions() as session:
            row = (
                await session.execute(
                    select(MoveModel).where(MoveModel.id == move_id, MoveModel.owner_id == owner_id)
                )
            ).scalar_one_or_none()
            return _to_move(row) if row else None

    async def save(self, move: Move) -> bool:
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                update(MoveModel)
                .where(MoveModel.id == move.id, MoveModel.owner_id == move.owner_id)
                .values(name=move.name, move_date=move.move_date, updated_at=move.updated_at)
                .returning(MoveModel.id)
            )
            return result.first() is not None

    async def save_profile(self, move: Move) -> bool:
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                update(MoveModel)
                .where(MoveModel.id == move.id, MoveModel.owner_id == move.owner_id)
                .values(
                    move_date=move.move_date,
                    updated_at=move.updated_at,
                    **_profile_values(move.profile),
                )
                .returning(MoveModel.id)
            )
            return result.first() is not None

    async def delete(self, owner_id: UUID, move_id: UUID) -> bool:
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                delete(MoveModel)
                .where(MoveModel.id == move_id, MoveModel.owner_id == owner_id)
                .returning(MoveModel.id)
            )
            return result.first() is not None


def _move_of_room(owner_id: UUID, room_id: UUID):
    return (
        select(RoomModel.move_id)
        .where(RoomModel.id == room_id, RoomModel.owner_id == owner_id)
        .scalar_subquery()
    )


def _move_of_item(owner_id: UUID, item_id: UUID):
    return (
        select(RoomModel.move_id)
        .join(RoomItemModel, RoomItemModel.room_id == RoomModel.id)
        .where(RoomItemModel.id == item_id, RoomItemModel.owner_id == owner_id)
        .scalar_subquery()
    )


async def _touch_move(session: AsyncSession, owner_id: UUID, move_id, at: datetime) -> None:
    """La actividad sobre el contenido de una mudanza la marca como modificada (spec 12, R5.12).

    Va en la MISMA transacción que la operación: si esta se revierte, la mudanza no se toca. Nunca
    retrocede (`greatest`). Si el padre no existe o es de otro usuario (`move_id` nulo o ajeno) no
    casa ninguna fila y no hace nada.
    """
    await session.execute(
        update(MoveModel)
        .where(MoveModel.id == move_id, MoveModel.owner_id == owner_id)
        .values(updated_at=func.greatest(MoveModel.updated_at, at))
    )


@_translate_db_errors
class SqlRoomRepository(RoomRepository):
    def __init__(self, session_factory: SessionFactory) -> None:
        self._sessions = session_factory

    async def add_with_limit(self, room: Room, max_rooms: int) -> Room | None:
        async with self._sessions() as session, session.begin():
            await _lock_owner(session, room.owner_id)
            parent = await _count(
                session,
                MoveModel.id,
                MoveModel.id == room.move_id,
                MoveModel.owner_id == room.owner_id,
            )
            if not parent:
                return None
            where = (RoomModel.move_id == room.move_id, RoomModel.owner_id == room.owner_id)
            if await _count(session, RoomModel.id, *where) >= max_rooms:
                raise ResourceLimitReachedError("rooms")
            last = (
                await session.execute(select(func.max(RoomModel.position)).where(*where))
            ).scalar_one()
            stored = replace(room, position=0 if last is None else last + 1)
            session.add(
                RoomModel(
                    id=stored.id,
                    move_id=stored.move_id,
                    owner_id=stored.owner_id,
                    name=stored.name,
                    room_type=stored.room_type.value,
                    position=stored.position,
                    created_at=stored.created_at,
                    updated_at=stored.updated_at,
                )
            )
            await _touch_move(session, stored.owner_id, stored.move_id, stored.updated_at)
            return stored

    async def list_by_move(self, owner_id: UUID, move_id: UUID) -> list[Room]:
        async with self._sessions() as session:
            rows = (
                await session.execute(
                    select(RoomModel)
                    .where(RoomModel.move_id == move_id, RoomModel.owner_id == owner_id)
                    .order_by(RoomModel.position, RoomModel.created_at, RoomModel.id)
                )
            ).scalars()
            return [_to_room(r) for r in rows]

    async def get(self, owner_id: UUID, room_id: UUID) -> Room | None:
        async with self._sessions() as session:
            row = (
                await session.execute(
                    select(RoomModel).where(RoomModel.id == room_id, RoomModel.owner_id == owner_id)
                )
            ).scalar_one_or_none()
            return _to_room(row) if row else None

    async def save(self, room: Room) -> bool:
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                update(RoomModel)
                .where(RoomModel.id == room.id, RoomModel.owner_id == room.owner_id)
                .values(name=room.name, room_type=room.room_type.value, updated_at=room.updated_at)
                .returning(RoomModel.id)
            )
            found = result.first() is not None
            if found:
                await _touch_move(
                    session, room.owner_id, _move_of_room(room.owner_id, room.id), room.updated_at
                )
            return found

    async def delete(self, owner_id: UUID, room_id: UUID) -> bool:
        async with self._sessions() as session, session.begin():
            # Antes de borrar: después ya no se sabría de qué mudanza era
            await _touch_move(
                session, owner_id, _move_of_room(owner_id, room_id), datetime.now(UTC)
            )
            result = await session.execute(
                delete(RoomModel)
                .where(RoomModel.id == room_id, RoomModel.owner_id == owner_id)
                .returning(RoomModel.id)
            )
            return result.first() is not None

    async def summaries(self, owner_id: UUID, move_id: UUID) -> list[RoomSummary]:
        pending = func.count(RoomItemModel.id).filter(
            RoomItemModel.status == ItemStatus.NEEDS_REVIEW.value
        )
        volume = func.coalesce(
            func.sum(RoomItemModel.quantity * RoomItemModel.unit_volume_m3), Decimal(0)
        )
        stmt = (
            select(RoomModel.id, func.count(RoomItemModel.id), volume, pending)
            .select_from(RoomModel)
            .outerjoin(
                RoomItemModel,
                (RoomItemModel.room_id == RoomModel.id)
                & (RoomItemModel.owner_id == RoomModel.owner_id),
            )
            .where(RoomModel.move_id == move_id, RoomModel.owner_id == owner_id)
            .group_by(RoomModel.id, RoomModel.position, RoomModel.created_at)
            .order_by(RoomModel.position, RoomModel.created_at, RoomModel.id)
        )
        async with self._sessions() as session:
            rows = (await session.execute(stmt)).all()
        return [RoomSummary(r[0], r[1], Decimal(r[2]), r[3]) for r in rows]


@_translate_db_errors
class SqlItemRepository(ItemRepository):
    def __init__(self, session_factory: SessionFactory) -> None:
        self._sessions = session_factory

    @staticmethod
    async def _room_exists(session: AsyncSession, owner_id: UUID, room_id: UUID) -> bool:
        return bool(
            await _count(
                session, RoomModel.id, RoomModel.id == room_id, RoomModel.owner_id == owner_id
            )
        )

    async def add_with_limit(self, item: RoomItem, max_items: int) -> bool:
        async with self._sessions() as session, session.begin():
            await _lock_owner(session, item.owner_id)
            if not await self._room_exists(session, item.owner_id, item.room_id):
                return False
            where = (RoomItemModel.room_id == item.room_id, RoomItemModel.owner_id == item.owner_id)
            if await _count(session, RoomItemModel.id, *where) >= max_items:
                raise ResourceLimitReachedError("items")
            session.add(_new_item_row(item))
            await _touch_move(
                session, item.owner_id, _move_of_room(item.owner_id, item.room_id), item.updated_at
            )
            return True

    async def import_items(
        self,
        owner_id: UUID,
        room_id: UUID,
        items: Sequence[RoomItem],
        mode: ImportMode,
        max_items: int,
    ) -> ImportOutcome | None:
        if any(i.owner_id != owner_id or i.room_id != room_id for i in items):
            raise ValueError("los objetos a importar no pertenecen a la habitación indicada")
        async with self._sessions() as session, session.begin():
            await _lock_owner(session, owner_id)
            if not await self._room_exists(session, owner_id, room_id):
                return None
            where = (RoomItemModel.room_id == room_id, RoomItemModel.owner_id == owner_id)
            replaced = kept = 0
            if mode is ImportMode.REPLACE_AI:
                ai = RoomItemModel.source == ItemSource.AI.value
                kept = await _count(
                    session, RoomItemModel.id, *where, ai, RoomItemModel.user_edited.is_(True)
                )
                deleted = await session.execute(
                    delete(RoomItemModel)
                    .where(*where, ai, RoomItemModel.user_edited.is_(False))
                    .returning(RoomItemModel.id)
                )
                replaced = len(deleted.all())
            # Se comprueba DESPUÉS de borrar y ANTES de insertar; si falla, la transacción entera
            # (también el borrado) se revierte: nunca hay guardado parcial.
            if await _count(session, RoomItemModel.id, *where) + len(items) > max_items:
                raise ResourceLimitReachedError("items")
            session.add_all(_new_item_row(i) for i in items)
            at = max((i.updated_at for i in items), default=datetime.now(UTC))
            await _touch_move(session, owner_id, _move_of_room(owner_id, room_id), at)
            return ImportOutcome(added=len(items), replaced=replaced, kept_edited=kept)

    async def get(self, owner_id: UUID, item_id: UUID) -> RoomItem | None:
        async with self._sessions() as session:
            row = (
                await session.execute(
                    select(RoomItemModel).where(
                        RoomItemModel.id == item_id, RoomItemModel.owner_id == owner_id
                    )
                )
            ).scalar_one_or_none()
            return _to_item(row) if row else None

    async def list_by_room(self, owner_id: UUID, room_id: UUID) -> list[RoomItem]:
        async with self._sessions() as session:
            rows = (
                await session.execute(
                    select(RoomItemModel)
                    .where(RoomItemModel.room_id == room_id, RoomItemModel.owner_id == owner_id)
                    .order_by(RoomItemModel.created_at, RoomItemModel.id)
                )
            ).scalars()
            return [_to_item(r) for r in rows]

    async def list_by_move(self, owner_id: UUID, move_id: UUID) -> list[RoomItem]:
        async with self._sessions() as session:
            rows = (
                await session.execute(
                    select(RoomItemModel)
                    .join(
                        RoomModel,
                        (RoomModel.id == RoomItemModel.room_id)
                        & (RoomModel.owner_id == RoomItemModel.owner_id),
                    )
                    .where(RoomModel.move_id == move_id, RoomItemModel.owner_id == owner_id)
                    .order_by(RoomModel.position, RoomItemModel.created_at, RoomItemModel.id)
                )
            ).scalars()
            return [_to_item(r) for r in rows]

    async def save(self, item: RoomItem) -> bool:
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                update(RoomItemModel)
                .where(RoomItemModel.id == item.id, RoomItemModel.owner_id == item.owner_id)
                .values(**_item_values(item))
                .returning(RoomItemModel.id)
            )
            found = result.first() is not None
            if found:
                await _touch_move(
                    session, item.owner_id, _move_of_item(item.owner_id, item.id), item.updated_at
                )
            return found

    async def delete(self, owner_id: UUID, item_id: UUID) -> bool:
        async with self._sessions() as session, session.begin():
            await _touch_move(
                session, owner_id, _move_of_item(owner_id, item_id), datetime.now(UTC)
            )
            result = await session.execute(
                delete(RoomItemModel)
                .where(RoomItemModel.id == item_id, RoomItemModel.owner_id == owner_id)
                .returning(RoomItemModel.id)
            )
            return result.first() is not None
