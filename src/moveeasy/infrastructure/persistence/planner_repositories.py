"""Repositorios SQL del planificador (spec 09 §7). Todas las consultas filtran por `owner_id` y
`move_id`; la versión optimista, la unicidad `(move_id, template_id)` y los límites los decide
Postgres dentro de una transacción corta."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.application.planner.ports import (
    ChecklistChanges,
    ChecklistRepository,
    PlannerRepository,
)
from moveeasy.domain.exceptions import LimitReachedError, VersionConflictError
from moveeasy.domain.planner import (
    AppLink,
    Category,
    ChecklistItem,
    HousingOrigin,
    ItemStatus,
    MovePlanner,
    MovingMode,
    Phase,
    Priority,
    Profile,
    Tri,
)
from moveeasy.infrastructure.persistence.models import ChecklistItemModel, PlannerModel
from moveeasy.infrastructure.persistence.repositories import (
    SessionFactory,
    _sqlstate,
    _translate_db_errors,
)

_UNIQUE_VIOLATION = "23505"
_FOREIGN_KEY_VIOLATION = "23503"
# Campos que cambia la reconciliación sobre una tarea PENDIENTE (nunca estado, nota ni completed_at)
_RECONCILED = (
    "title", "description", "phase", "due_date", "priority", "category", "guide_topic",
    "assistant_prompt", "app_link", "compressed", "sort_order", "updated_at",
)  # fmt: skip


def _to_planner(row: PlannerModel) -> MovePlanner:
    return MovePlanner(
        move_id=row.move_id,
        owner_id=row.owner_id,
        move_date=row.move_date,
        profile=Profile(
            moving_mode=MovingMode(row.moving_mode),
            housing_origin=HousingOrigin(row.housing_origin),
            elevator_origin=Tri(row.elevator_origin),
            elevator_destination=Tri(row.elevator_destination),
            change_municipality=row.change_municipality,
            has_pets=row.has_pets,
            has_school_children=row.has_school_children,
            needs_storage=row.needs_storage,
        ),
        version=row.version,
        catalog_version=row.catalog_version,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _planner_values(planner: MovePlanner) -> dict[str, Any]:
    p = planner.profile
    return {
        "move_date": planner.move_date,
        "moving_mode": p.moving_mode.value,
        "housing_origin": p.housing_origin.value,
        "elevator_origin": p.elevator_origin.value,
        "elevator_destination": p.elevator_destination.value,
        "change_municipality": p.change_municipality,
        "has_pets": p.has_pets,
        "has_school_children": p.has_school_children,
        "needs_storage": p.needs_storage,
        "version": planner.version,
        "catalog_version": planner.catalog_version,
        "updated_at": planner.updated_at,
    }


def _to_item(row: ChecklistItemModel) -> ChecklistItem:
    return ChecklistItem(
        id=row.id,
        owner_id=row.owner_id,
        move_id=row.move_id,
        template_id=row.template_id,
        title=row.title,
        description=row.description,
        phase=Phase(row.phase),
        due_date=row.due_date,
        status=ItemStatus(row.status),
        priority=Priority(row.priority),
        category=Category(row.category) if row.category else None,
        is_custom=row.is_custom,
        compressed=row.compressed,
        due_date_overridden=row.due_date_overridden,
        note=row.note,
        guide_topic=row.guide_topic,
        assistant_prompt=row.assistant_prompt,
        app_link=AppLink(row.app_link) if row.app_link else None,
        completed_at=row.completed_at,
        sort_order=row.sort_order,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _item_values(item: ChecklistItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "owner_id": item.owner_id,
        "move_id": item.move_id,
        "template_id": item.template_id,
        "title": item.title,
        "description": item.description,
        "phase": item.phase.value,
        "due_date": item.due_date,
        "status": item.status.value,
        "priority": item.priority.value,
        "category": item.category.value if item.category else None,
        "is_custom": item.is_custom,
        "compressed": item.compressed,
        "due_date_overridden": item.due_date_overridden,
        "note": item.note,
        "guide_topic": item.guide_topic,
        "assistant_prompt": item.assistant_prompt,
        "app_link": item.app_link.value if item.app_link else None,
        "completed_at": item.completed_at,
        "sort_order": item.sort_order,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


async def _lock_planner(session: AsyncSession, move_id: UUID) -> None:
    """Serializa las escrituras del mismo planificador (límites y reconciliación)."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"planner:{move_id}"},
    )


def _conflict_or_missing(exc: IntegrityError) -> None:
    """Unicidad → conflicto de versión (otra petición se adelantó); FK → la mudanza ya no existe."""
    state = _sqlstate(exc)
    if state == _UNIQUE_VIOLATION:
        raise VersionConflictError from None
    if state == _FOREIGN_KEY_VIOLATION:
        raise ResourceNotFoundError from None


@_translate_db_errors
class SqlPlannerRepository(PlannerRepository):
    def __init__(self, session_factory: SessionFactory) -> None:
        self._sessions = session_factory

    async def get(self, owner_id: UUID, move_id: UUID) -> MovePlanner | None:
        async with self._sessions() as session:
            row = (
                await session.execute(
                    select(PlannerModel).where(
                        PlannerModel.move_id == move_id, PlannerModel.owner_id == owner_id
                    )
                )
            ).scalar_one_or_none()
            return _to_planner(row) if row else None

    async def create(self, planner: MovePlanner, items: Sequence[ChecklistItem]) -> None:
        try:
            async with self._sessions() as session, session.begin():
                session.add(
                    PlannerModel(
                        move_id=planner.move_id,
                        owner_id=planner.owner_id,
                        created_at=planner.created_at,
                        **_planner_values(planner),
                    )
                )
                await session.flush()  # el planificador debe existir antes que sus tareas
                session.add_all(ChecklistItemModel(**_item_values(i)) for i in items)
        except IntegrityError as exc:
            _conflict_or_missing(exc)
            raise

    async def update(
        self, planner: MovePlanner, expected_version: int, changes: ChecklistChanges
    ) -> None:
        try:
            async with self._sessions() as session, session.begin():
                await _lock_planner(session, planner.move_id)
                moved = await session.execute(
                    update(PlannerModel)
                    .where(
                        PlannerModel.move_id == planner.move_id,
                        PlannerModel.owner_id == planner.owner_id,
                        PlannerModel.version == expected_version,
                    )
                    .values(**_planner_values(planner))
                    .returning(PlannerModel.move_id)
                )
                if moved.scalar_one_or_none() is None:  # otra petición se adelantó: nada se aplica
                    raise VersionConflictError
                await self._apply(session, planner, changes)
        except IntegrityError as exc:
            _conflict_or_missing(exc)
            raise

    @staticmethod
    async def _apply(
        session: AsyncSession, planner: MovePlanner, changes: ChecklistChanges
    ) -> None:
        mine = (
            ChecklistItemModel.move_id == planner.move_id,
            ChecklistItemModel.owner_id == planner.owner_id,
        )
        for item in changes.updates:
            values = {k: v for k, v in _item_values(item).items() if k in _RECONCILED}
            # Solo si SIGUE pendiente: lo que el usuario cerró entretanto no se pisa
            await session.execute(
                update(ChecklistItemModel)
                .where(*mine, ChecklistItemModel.id == item.id)
                .where(ChecklistItemModel.status == ItemStatus.PENDING.value)
                .values(**values)
            )
        if changes.removes:
            await session.execute(
                delete(ChecklistItemModel)
                .where(*mine, ChecklistItemModel.id.in_(changes.removes))
                .where(ChecklistItemModel.status == ItemStatus.PENDING.value)
            )
        session.add_all(ChecklistItemModel(**_item_values(i)) for i in changes.creates)
        await session.flush()

    async def delete(self, owner_id: UUID, move_id: UUID) -> bool:
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                delete(PlannerModel)
                .where(PlannerModel.move_id == move_id, PlannerModel.owner_id == owner_id)
                .returning(PlannerModel.move_id)
            )
            return result.scalar_one_or_none() is not None


@_translate_db_errors
class SqlChecklistRepository(ChecklistRepository):
    def __init__(self, session_factory: SessionFactory) -> None:
        self._sessions = session_factory

    async def get_item(self, owner_id: UUID, move_id: UUID, item_id: UUID) -> ChecklistItem | None:
        async with self._sessions() as session:
            row = (
                await session.execute(
                    select(ChecklistItemModel).where(
                        ChecklistItemModel.id == item_id,
                        ChecklistItemModel.owner_id == owner_id,
                        ChecklistItemModel.move_id == move_id,
                    )
                )
            ).scalar_one_or_none()
            return _to_item(row) if row else None

    async def list_items(self, owner_id: UUID, move_id: UUID) -> list[ChecklistItem]:
        async with self._sessions() as session:
            rows = (
                await session.execute(
                    select(ChecklistItemModel)
                    .where(
                        ChecklistItemModel.owner_id == owner_id,
                        ChecklistItemModel.move_id == move_id,
                    )
                    .order_by(
                        ChecklistItemModel.due_date,
                        ChecklistItemModel.sort_order,
                        ChecklistItemModel.created_at,
                        ChecklistItemModel.id,
                    )
                )
            ).scalars()
            return [_to_item(r) for r in rows]

    async def add_custom(self, item: ChecklistItem, max_custom: int, max_total: int) -> None:
        try:
            async with self._sessions() as session, session.begin():
                await _lock_planner(session, item.move_id)
                scope = (
                    ChecklistItemModel.move_id == item.move_id,
                    ChecklistItemModel.owner_id == item.owner_id,
                )
                total = (
                    await session.execute(select(func.count(ChecklistItemModel.id)).where(*scope))
                ).scalar_one()
                custom = (
                    await session.execute(
                        select(func.count(ChecklistItemModel.id)).where(
                            *scope, ChecklistItemModel.is_custom.is_(True)
                        )
                    )
                ).scalar_one()
                if custom >= max_custom or total >= max_total:
                    raise LimitReachedError("límite de tareas alcanzado")
                session.add(ChecklistItemModel(**_item_values(item)))
        except IntegrityError as exc:
            if _sqlstate(exc) == _FOREIGN_KEY_VIOLATION:  # el planificador se borró entretanto
                raise ResourceNotFoundError from None
            raise

    async def save_item(self, item: ChecklistItem) -> bool:
        editable = (
            "status", "note", "due_date", "phase", "due_date_overridden", "compressed",
            "completed_at", "updated_at",
        )  # fmt: skip
        values = {k: v for k, v in _item_values(item).items() if k in editable}
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                update(ChecklistItemModel)
                .where(
                    ChecklistItemModel.id == item.id,
                    ChecklistItemModel.owner_id == item.owner_id,
                    ChecklistItemModel.move_id == item.move_id,
                )
                .values(**values)
                .returning(ChecklistItemModel.id)
            )
            return result.scalar_one_or_none() is not None

    async def delete_custom(self, owner_id: UUID, move_id: UUID, item_id: UUID) -> bool:
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                delete(ChecklistItemModel)
                .where(
                    ChecklistItemModel.id == item_id,
                    ChecklistItemModel.owner_id == owner_id,
                    ChecklistItemModel.move_id == move_id,
                    ChecklistItemModel.is_custom.is_(True),
                )
                .returning(ChecklistItemModel.id)
            )
            return result.scalar_one_or_none() is not None
