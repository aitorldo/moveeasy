"""«Mundo» en memoria para las herramientas del checklist (spec 07c): mudanzas, planificadores y
tareas de dos usuarios, un reloj fijo en Europe/Madrid y lectores que anotan sus llamadas."""

from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from moveeasy.application.assistant.read_tools.support import ToolLimits
from moveeasy.application.planner.calendar import LocalCalendar
from moveeasy.application.planner.ports import ChecklistReader, PlannerReader
from moveeasy.application.ports import MoveReader
from moveeasy.domain.inventory import Move
from moveeasy.domain.planner import ChecklistItem, MovePlanner, Profile
from moveeasy.infrastructure.planner_catalog import JsonTaskCatalog
from tests.unit.application.planner_fakes import (
    FakeChecklistRepository,
    FakePlannerRepository,
    MutableClock,
    PlannerStore,
)
from tests.unit.application.read_tools_world import ALICE, BOB, LIMITS, World, context
from tests.unit.domain.planner_helpers import item as make_unit_item

MADRID = ZoneInfo("Europe/Madrid")
NOW = datetime(2026, 10, 8, 10, 0, tzinfo=UTC)
TODAY = date(2026, 10, 8)
CATALOG = JsonTaskCatalog()

__all__ = ["ALICE", "BOB", "CATALOG", "LIMITS", "TODAY", "ChecklistWorld", "context", "days"]


def days(n: int) -> date:
    return TODAY + timedelta(days=n)


class SpyMoves(MoveReader):
    def __init__(self, inner: MoveReader, calls: list[tuple[Any, ...]]) -> None:
        self._inner, self.calls = inner, calls

    async def list_by_owner(self, owner_id: UUID) -> list[Move]:
        self.calls.append(("moves.list_by_owner", owner_id))
        return await self._inner.list_by_owner(owner_id)

    async def get(self, owner_id: UUID, move_id: UUID) -> Move | None:
        self.calls.append(("moves.get", owner_id, move_id))
        return await self._inner.get(owner_id, move_id)


class SpyPlanners(PlannerReader):
    def __init__(self, inner: PlannerReader, calls: list[tuple[Any, ...]]) -> None:
        self._inner, self.calls = inner, calls

    async def get(self, owner_id: UUID, move_id: UUID) -> MovePlanner | None:
        self.calls.append(("planners.get", owner_id, move_id))
        return await self._inner.get(owner_id, move_id)


class SpyChecklist(ChecklistReader):
    def __init__(self, inner: ChecklistReader, calls: list[tuple[Any, ...]]) -> None:
        self._inner, self.calls = inner, calls

    async def get_item(self, owner_id: UUID, move_id: UUID, item_id: UUID) -> ChecklistItem | None:
        self.calls.append(("checklist.get_item", owner_id, move_id, item_id))
        return await self._inner.get_item(owner_id, move_id, item_id)

    async def list_items(self, owner_id: UUID, move_id: UUID) -> list[ChecklistItem]:
        self.calls.append(("checklist.list_items", owner_id, move_id))
        return await self._inner.list_items(owner_id, move_id)


@dataclass
class ChecklistWorld:
    world: World = field(default_factory=World)
    store: PlannerStore = field(default_factory=PlannerStore)
    clock: MutableClock = field(default_factory=lambda: MutableClock(NOW))
    calls: list[tuple[Any, ...]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.moves: MoveReader = SpyMoves(self.world.moves, self.calls)
        self.planners: PlannerReader = SpyPlanners(FakePlannerRepository(self.store), self.calls)
        self.items: ChecklistReader = SpyChecklist(FakeChecklistRepository(self.store), self.calls)
        self.calendar = LocalCalendar(self.clock, MADRID)
        self.catalog = CATALOG
        self.limits: ToolLimits = LIMITS

    async def move(self, owner: UUID = ALICE, **kw: Any) -> Move:
        return await self.world.move(owner, **kw)

    def planner(
        self, move: Move, move_date: date | None = None, profile: Profile | None = None
    ) -> MovePlanner:
        planner = MovePlanner(
            move_id=move.id,
            owner_id=move.owner_id,
            move_date=move_date or days(30),
            profile=profile or Profile(),
            version=1,
            catalog_version=1,
            created_at=NOW,
            updated_at=NOW,
        )
        self.store.planners[move.id] = planner
        return planner

    def task(self, move: Move, **kw: Any) -> ChecklistItem:
        base = make_unit_item(**kw)
        item = replace(base, owner_id=move.owner_id, move_id=move.id, id=kw.get("id_") or uuid4())
        if item.is_custom:  # las propias no tienen categoría de catálogo (spec 09)
            item = replace(item, category=None)
        self.store.items[item.id] = item
        return item

    def forget_calls(self) -> list[tuple[Any, ...]]:
        taken = list(self.calls)
        self.calls.clear()
        return taken
