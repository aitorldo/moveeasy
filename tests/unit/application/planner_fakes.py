"""Repositorios en memoria del planificador: replican el contrato de los puertos (filtran por
`owner_id`, límites atómicos, versión optimista y cascada al borrar)."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from moveeasy.application.planner.ports import (
    ChecklistChanges,
    ChecklistRepository,
    PlanFactsProvider,
    PlannerRepository,
)
from moveeasy.application.ports import Clock, IdGenerator
from moveeasy.domain.exceptions import LimitReachedError, VersionConflictError
from moveeasy.domain.planner import ChecklistItem, MovePlanner, PlanFacts


class MutableClock(Clock):
    def __init__(self, now: datetime = datetime(2026, 10, 8, 10, 0, tzinfo=UTC)) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


class RandomIds(IdGenerator):
    def new_id(self) -> UUID:
        return uuid4()


class PlannerStore:
    """Estado compartido por los dos repositorios (como las tablas de una misma BD)."""

    def __init__(self) -> None:
        self.planners: dict[UUID, MovePlanner] = {}  # por move_id
        self.items: dict[UUID, ChecklistItem] = {}
        self.fail_on_update = False  # simula un fallo a mitad de la transacción

    def drop_move(self, move_id: UUID) -> None:
        self.planners.pop(move_id, None)
        for item_id in [i.id for i in self.items.values() if i.move_id == move_id]:
            del self.items[item_id]


class FakePlannerRepository(PlannerRepository):
    def __init__(self, store: PlannerStore) -> None:
        self.store = store

    async def get(self, owner_id: UUID, move_id: UUID) -> MovePlanner | None:
        planner = self.store.planners.get(move_id)
        return planner if planner and planner.owner_id == owner_id else None

    async def create(self, planner: MovePlanner, items: Sequence[ChecklistItem]) -> None:
        if planner.move_id in self.store.planners:
            raise VersionConflictError
        self.store.planners[planner.move_id] = planner
        for item in items:
            self.store.items[item.id] = item

    async def update(
        self, planner: MovePlanner, expected_version: int, changes: ChecklistChanges
    ) -> None:
        current = self.store.planners.get(planner.move_id)
        if current is None or current.version != expected_version:
            raise VersionConflictError
        snapshot = dict(self.store.items)
        try:
            for item in changes.creates:
                template_ids = {
                    i.template_id for i in self.store.items.values() if i.move_id == planner.move_id
                }
                if item.template_id in template_ids:
                    raise VersionConflictError  # restricción única (move_id, template_id)
                self.store.items[item.id] = item
            if self.store.fail_on_update:
                raise RuntimeError("fallo a mitad de la transacción")
            for item in changes.updates:
                self.store.items[item.id] = item
            for item_id in changes.removes:
                self.store.items.pop(item_id, None)
        except Exception:
            self.store.items = snapshot  # rollback
            raise
        self.store.planners[planner.move_id] = planner

    async def delete(self, owner_id: UUID, move_id: UUID) -> bool:
        if await self.get(owner_id, move_id) is None:
            return False
        self.store.drop_move(move_id)
        return True


class FakeChecklistRepository(ChecklistRepository):
    def __init__(self, store: PlannerStore) -> None:
        self.store = store

    async def get_item(self, owner_id: UUID, move_id: UUID, item_id: UUID) -> ChecklistItem | None:
        item = self.store.items.get(item_id)
        return item if item and item.owner_id == owner_id and item.move_id == move_id else None

    async def list_items(self, owner_id: UUID, move_id: UUID) -> list[ChecklistItem]:
        return [
            i for i in self.store.items.values() if i.owner_id == owner_id and i.move_id == move_id
        ]

    async def add_custom(self, item: ChecklistItem, max_custom: int, max_total: int) -> None:
        mine = await self.list_items(item.owner_id, item.move_id)
        if sum(1 for i in mine if i.is_custom) >= max_custom or len(mine) >= max_total:
            raise LimitReachedError("límite alcanzado")
        self.store.items[item.id] = item

    async def save_item(self, item: ChecklistItem) -> bool:
        if await self.get_item(item.owner_id, item.move_id, item.id) is None:
            return False
        self.store.items[item.id] = replace(item)
        return True

    async def delete_custom(self, owner_id: UUID, move_id: UUID, item_id: UUID) -> bool:
        item = await self.get_item(owner_id, move_id, item_id)
        if item is None or not item.is_custom:
            return False
        del self.store.items[item_id]
        return True


class FakePlanFacts(PlanFactsProvider):
    def __init__(self, facts: PlanFacts = PlanFacts()) -> None:  # noqa: B008
        self.facts, self.calls = facts, 0

    async def get_facts(self, owner_id: UUID, move_id: UUID) -> PlanFacts:
        self.calls += 1
        return self.facts
