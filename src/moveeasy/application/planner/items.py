"""Spec 09 §5.5-§5.8, §6: tareas del checklist (listar, editar, crear, borrar) y progreso."""

from dataclasses import dataclass, replace
from datetime import date
from uuid import UUID

from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.application.planner.calendar import LocalCalendar
from moveeasy.application.planner.planner import PlannerLimits
from moveeasy.application.planner.ports import (
    ChecklistReader,
    ChecklistRepository,
    PlannerRepository,
)
from moveeasy.application.ports import Clock, IdGenerator, MoveReader, TaskCatalogRepository
from moveeasy.domain.exceptions import (
    InvalidDueDateError,
    ItemNotFoundError,
    PlannerNotFoundError,
    TemplateItemNotDeletableError,
)
from moveeasy.domain.planner import (
    ChecklistItem,
    ItemStatus,
    MovePlanner,
    Phase,
    Priority,
    Urgency,
)
from moveeasy.domain.planner_rules import (
    MAX_NOTE_CHARS,
    MAX_TITLE_CHARS,
    DueDateCalculator,
    Progress,
    compute_progress,
    compute_urgency,
    phase_for,
    sanitize_planner_text,
    sort_items,
    validate_due_date,
)

CUSTOM_SORT_ORDER = (
    100_000  # las personalizadas van después de las de plantilla a igualdad de fecha
)


@dataclass(frozen=True)
class ItemView:
    item: ChecklistItem
    urgency: Urgency | None  # derivada al leer, nunca persistida (§5.6)


class _Scoped:
    """Comprueba que la mudanza es del usuario antes de tocar nada (404 uniforme)."""

    def __init__(self, moves: MoveReader, planners: PlannerRepository) -> None:
        self._moves, self._planners = moves, planners

    async def planner(self, owner_id: UUID, move_id: UUID) -> MovePlanner:
        if await self._moves.get(owner_id, move_id) is None:
            raise ResourceNotFoundError
        planner = await self._planners.get(owner_id, move_id)
        if planner is None:
            raise PlannerNotFoundError
        return planner


class ListItems:
    def __init__(self, moves: MoveReader, items: ChecklistReader, calendar: LocalCalendar) -> None:
        self._moves, self._items, self._calendar = moves, items, calendar

    async def execute(
        self,
        owner_id: UUID,
        move_id: UUID,
        *,
        phase: Phase | None = None,
        status: ItemStatus | None = None,
        urgency: Urgency | None = None,
    ) -> list[ItemView]:
        """Filtros combinables; orden estable de §5.2 (fecha, prioridad, orden del catálogo)."""
        if await self._moves.get(owner_id, move_id) is None:
            raise ResourceNotFoundError
        today = self._calendar.today()
        views = [
            ItemView(i, compute_urgency(i, today))
            for i in sort_items(await self._items.list_items(owner_id, move_id))
        ]
        return [
            v
            for v in views
            if (phase is None or v.item.phase is phase)
            and (status is None or v.item.status is status)
            and (urgency is None or v.urgency is urgency)
        ]


@dataclass(frozen=True)
class UpdateItemCommand:
    status: ItemStatus | None = None
    note: str | None = None
    due_date: date | None = None
    reset_due_date: bool = False


class UpdateItem:
    def __init__(
        self,
        moves: MoveReader,
        planners: PlannerRepository,
        items: ChecklistRepository,
        catalog: TaskCatalogRepository,
        calendar: LocalCalendar,
        clock: Clock,
    ) -> None:
        self._scope = _Scoped(moves, planners)
        self._items, self._catalog, self._calendar, self._clock = items, catalog, calendar, clock

    async def execute(
        self, owner_id: UUID, move_id: UUID, item_id: UUID, command: UpdateItemCommand
    ) -> ItemView:
        planner = await self._scope.planner(owner_id, move_id)
        item = await self._items.get_item(owner_id, move_id, item_id)
        if item is None:
            raise ItemNotFoundError
        today = self._calendar.today()
        changes: dict[str, object] = {}
        if command.status is not None:
            changes.update(self._status_changes(item, command.status))
        if command.note is not None:
            changes["note"] = sanitize_planner_text(command.note, MAX_NOTE_CHARS, allow_empty=True)
        changes.update(self._date_changes(item, planner, command, today))
        updated = replace(item, **changes, updated_at=self._clock.now())  # type: ignore[arg-type]
        if not await self._items.save_item(updated):
            raise ItemNotFoundError  # borrada entre la lectura y la escritura
        return ItemView(updated, compute_urgency(updated, today))

    def _status_changes(self, item: ChecklistItem, status: ItemStatus) -> dict[str, object]:
        if status is item.status:
            return {}
        done_at = self._clock.now() if status is ItemStatus.DONE else None  # hora del servidor, UTC
        return {"status": status, "completed_at": done_at}

    def _date_changes(
        self, item: ChecklistItem, planner: MovePlanner, command: UpdateItemCommand, today: date
    ) -> dict[str, object]:
        if command.due_date is not None and command.reset_due_date:
            raise InvalidDueDateError("indica due_date o reset_due_date, no ambos")
        if command.reset_due_date:
            return self._reset(item, planner, today)
        if command.due_date is None:
            return {}
        validate_due_date(command.due_date, planner.move_date, today)
        if item.is_custom:  # la fase de una personalizada sigue a su fecha
            return {
                "due_date": command.due_date,
                "phase": phase_for((command.due_date - planner.move_date).days),
            }
        return {"due_date": command.due_date, "due_date_overridden": True, "compressed": False}

    def _reset(self, item: ChecklistItem, planner: MovePlanner, today: date) -> dict[str, object]:
        task = next(
            (t for t in self._catalog.get_catalog().tasks if t.id == item.template_id), None
        )
        if item.is_custom or task is None:
            raise InvalidDueDateError("esta tarea no tiene una fecha original que restablecer")
        due = DueDateCalculator().calculate(
            planner.move_date, task.offset_days, task.business_day, today
        )
        return {
            "due_date": due.due_date,
            "compressed": due.compressed,
            "due_date_overridden": False,
        }


class CreateCustomItem:
    def __init__(
        self,
        moves: MoveReader,
        planners: PlannerRepository,
        items: ChecklistRepository,
        calendar: LocalCalendar,
        clock: Clock,
        ids: IdGenerator,
        limits: PlannerLimits | None = None,
    ) -> None:
        self._scope = _Scoped(moves, planners)
        self._items, self._calendar, self._clock, self._ids = items, calendar, clock, ids
        self._limits = limits or PlannerLimits()

    async def execute(
        self, owner_id: UUID, move_id: UUID, title: str, due_date: date, note: str = ""
    ) -> ItemView:
        planner = await self._scope.planner(owner_id, move_id)
        today = self._calendar.today()
        clean_title = sanitize_planner_text(title, MAX_TITLE_CHARS)
        clean_note = sanitize_planner_text(note, MAX_NOTE_CHARS, allow_empty=True)
        validate_due_date(due_date, planner.move_date, today)
        now = self._clock.now()
        item = ChecklistItem(
            id=self._ids.new_id(), owner_id=owner_id, move_id=move_id, template_id=None,
            title=clean_title, description="", phase=phase_for((due_date - planner.move_date).days),
            due_date=due_date, status=ItemStatus.PENDING, priority=Priority.NORMAL, category=None,
            is_custom=True, compressed=False, due_date_overridden=False, note=clean_note,
            guide_topic=None, assistant_prompt=None, app_link=None, completed_at=None,
            sort_order=CUSTOM_SORT_ORDER, created_at=now, updated_at=now,
        )  # fmt: skip
        await self._items.add_custom(item, self._limits.max_custom, self._limits.max_total)
        return ItemView(item, compute_urgency(item, today))


class DeleteCustomItem:
    def __init__(self, moves: MoveReader, items: ChecklistRepository) -> None:
        self._moves, self._items = moves, items

    async def execute(self, owner_id: UUID, move_id: UUID, item_id: UUID) -> None:
        if await self._moves.get(owner_id, move_id) is None:
            raise ResourceNotFoundError
        item = await self._items.get_item(owner_id, move_id, item_id)
        if item is None:
            raise ItemNotFoundError
        if not item.is_custom:  # las de plantilla no se borran: se omiten (§5.5)
            raise TemplateItemNotDeletableError
        if not await self._items.delete_custom(owner_id, move_id, item_id):
            raise ItemNotFoundError


@dataclass(frozen=True)
class ProgressView:
    progress: Progress
    next_pending: list[ItemView]  # las próximas pendientes, con su urgencia derivada


class GetProgress:
    def __init__(
        self,
        moves: MoveReader,
        planners: PlannerRepository,
        items: ChecklistReader,
        calendar: LocalCalendar,
    ) -> None:
        self._scope = _Scoped(moves, planners)
        self._items, self._calendar = items, calendar

    async def execute(self, owner_id: UUID, move_id: UUID) -> ProgressView:
        await self._scope.planner(owner_id, move_id)
        today = self._calendar.today()
        progress = compute_progress(await self._items.list_items(owner_id, move_id), today)
        return ProgressView(
            progress, [ItemView(i, compute_urgency(i, today)) for i in progress.next_pending]
        )
