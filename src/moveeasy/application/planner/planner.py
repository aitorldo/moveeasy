"""Spec 09 §5.1, §5.4, §6: crear/actualizar, consultar, borrar y regenerar el planificador."""

import logging
import time
from dataclasses import dataclass, replace
from datetime import date
from typing import Any
from uuid import UUID

from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.application.planner.calendar import LocalCalendar
from moveeasy.application.planner.ports import (
    ChecklistChanges,
    ChecklistReader,
    PlanFactsProvider,
    PlannerRepository,
)
from moveeasy.application.ports import Clock, IdGenerator, MoveReader, TaskCatalogRepository
from moveeasy.application.profile.ports import ProfileReader
from moveeasy.application.profile.use_cases import UpdateMoveProfile
from moveeasy.domain.budget import Elevator
from moveeasy.domain.exceptions import (
    ExpectedVersionRequiredError,
    LimitReachedError,
    PlannerNotFoundError,
    VersionConflictError,
)
from moveeasy.domain.inventory import Move
from moveeasy.domain.move_profile import EXPLICIT_MODES, SCENARIO_MODE
from moveeasy.domain.planner import ChecklistItem, ItemStatus, MovePlanner, Profile, Tri
from moveeasy.domain.planner_rules import ItemDraft, ReconcileResult, reconcile, validate_move_date

MAX_ITEMS_PER_PLANNER = 300  # §5.7

# Solo ids, contadores y duración: nunca notas ni títulos (spec 09 §9, A09)
logger = logging.getLogger("moveeasy.planner")


@dataclass(frozen=True)
class PlannerLimits:
    max_custom: int = 100
    max_total: int = MAX_ITEMS_PER_PLANNER


@dataclass(frozen=True)
class ReconcileSummary:
    created: int
    updated: int
    removed: int
    kept: int


@dataclass(frozen=True)
class PlannerOutcome:
    planner: MovePlanner
    summary: ReconcileSummary
    created: bool  # True si se acaba de crear el planificador (201)
    applied: bool = True  # False en la vista previa (`dry_run`): no se guardó nada


def log_reconciled(
    event: str, planner: MovePlanner, summary: "ReconcileSummary", started: float
) -> None:
    logger.info(
        "%s move_id=%s owner_id=%s created=%d updated=%d removed=%d kept=%d version=%d ms=%d",
        event, planner.move_id, planner.owner_id, summary.created, summary.updated,
        summary.removed, summary.kept, planner.version, (time.monotonic() - started) * 1000,
    )  # fmt: skip


def summarize(result: ReconcileResult) -> ReconcileSummary:
    return ReconcileSummary(
        created=len(result.creates),
        updated=len(result.updates),
        removed=len(result.removes),
        kept=result.kept,
    )


def new_item(draft: ItemDraft, move: Move, ids: IdGenerator, clock: Clock) -> ChecklistItem:
    now = clock.now()
    return ChecklistItem(
        id=ids.new_id(), owner_id=move.owner_id, move_id=move.id, template_id=draft.template_id,
        title=draft.title, description=draft.description, phase=draft.phase,
        due_date=draft.due_date, status=ItemStatus.PENDING, priority=draft.priority,
        category=draft.category, is_custom=False, compressed=draft.compressed,
        due_date_overridden=False, note="", guide_topic=draft.guide_topic,
        assistant_prompt=draft.assistant_prompt, app_link=draft.app_link, completed_at=None,
        sort_order=draft.sort_order, created_at=now, updated_at=now,
    )  # fmt: skip


def refreshed(current: ChecklistItem, draft: ItemDraft, clock: Clock) -> ChecklistItem:
    return replace(
        current, title=draft.title, description=draft.description, phase=draft.phase,
        due_date=draft.due_date, priority=draft.priority, category=draft.category,
        guide_topic=draft.guide_topic, assistant_prompt=draft.assistant_prompt,
        app_link=draft.app_link, compressed=draft.compressed, sort_order=draft.sort_order,
        updated_at=clock.now(),
    )  # fmt: skip


class _PlannerBase:
    def __init__(
        self,
        moves: MoveReader,
        planners: PlannerRepository,
        items: ChecklistReader,
        catalog: TaskCatalogRepository,
        facts: PlanFactsProvider,
        calendar: LocalCalendar,
        clock: Clock,
        ids: IdGenerator,
        limits: PlannerLimits | None = None,
    ) -> None:
        self._moves, self._planners, self._items = moves, planners, items
        self._catalog, self._facts = catalog, facts
        self._calendar, self._clock, self._ids = calendar, clock, ids
        self._limits = limits or PlannerLimits()

    async def _move(self, owner_id: UUID, move_id: UUID) -> Move:
        move = await self._moves.get(owner_id, move_id)
        if move is None:  # inexistente o de otro usuario: el mismo 404
            raise ResourceNotFoundError
        return move

    async def _reconcile(
        self, move: Move, planner_date: date, profile: Profile, current: list[ChecklistItem]
    ) -> tuple[ReconcileResult, ChecklistChanges]:
        """Lee los hechos del plan (el paso caro) y calcula las operaciones y su materialización."""
        facts = await self._facts.get_facts(move.owner_id, move.id)
        result = reconcile(
            current,
            self._catalog.get_catalog(),
            profile,
            facts,
            planner_date,
            self._calendar.today(),
        )
        by_id = {i.id: i for i in current}
        resulting = len(current) + len(result.creates) - len(result.removes)
        if resulting > self._limits.max_total:
            raise LimitReachedError("se superaría el máximo de tareas del planificador")
        changes = ChecklistChanges(
            creates=tuple(new_item(d, move, self._ids, self._clock) for d in result.creates),
            updates=tuple(
                refreshed(by_id[u.item_id], u.draft, self._clock) for u in result.updates
            ),
            removes=result.removes,
        )
        return result, changes


class UpsertPlanner(_PlannerBase):
    def __init__(
        self,
        *args: Any,
        profiles: ProfileReader | None = None,
        profile_writer: UpdateMoveProfile | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._profiles, self._profile_writer = profiles, profile_writer

    async def _derived(self, owner_id: UUID, move_id: UUID, profile: Profile) -> Profile:
        """Modo de mudanza y cambio de municipio salen del perfil cuando se pueden derivar
        (spec 13 D4, D5); si no, vale lo que indique el cuestionario."""
        shared = await self._profiles.get(owner_id, move_id) if self._profiles else None
        if shared is None:
            return profile
        if shared.chosen_scenario is not None:
            profile = replace(profile, moving_mode=SCENARIO_MODE[shared.chosen_scenario])
        if shared.municipality_changed is not None:
            profile = replace(profile, change_municipality=shared.municipality_changed)
        return profile

    async def _forward(
        self, owner_id: UUID, move_id: UUID, move_date: date, profile: Profile
    ) -> None:
        """Reenvía al perfil los datos compartidos (spec 13 §5). `unknown` es el valor por defecto
        del cuestionario, no una respuesta: nunca pisa un dato conocido."""
        if self._profile_writer is None:
            return
        shared = await self._profiles.get(owner_id, move_id) if self._profiles else None
        changes: dict[str, Any] = {"move_date": move_date}
        for side, value in (
            ("origin", profile.elevator_origin),
            ("destination", profile.elevator_destination),
        ):
            if value is not Tri.UNKNOWN:
                changes[f"{side}_elevator"] = Elevator(value.value)
        if profile.moving_mode in EXPLICIT_MODES and (shared is None or not shared.chosen_scenario):
            changes["moving_mode"] = profile.moving_mode
        await self._profile_writer.execute(owner_id, move_id, changes)

    async def execute(
        self,
        owner_id: UUID,
        move_id: UUID,
        move_date: date,
        profile: Profile,
        expected_version: int | None,
        *,
        dry_run: bool = False,
    ) -> PlannerOutcome:
        """Crea o actualiza fecha + perfil y reconcilia (una transacción). `dry_run` calcula el
        efecto (cuántas tareas se añaden, cambian o quitan) sin guardar nada."""
        started = time.monotonic()
        move = await self._move(owner_id, move_id)
        validate_move_date(move_date, self._calendar.today())
        existing = await self._planners.get(owner_id, move_id)
        if existing is None:
            if expected_version is not None:  # el cliente creía que existía: está desfasado
                raise VersionConflictError
        elif expected_version is None:
            raise ExpectedVersionRequiredError("falta expected_version")
        elif expected_version != existing.version:
            raise VersionConflictError
        asked = profile
        profile = await self._derived(owner_id, move_id, profile)
        if existing is None:
            outcome = await self._create(move, move_date, profile, dry_run)
        else:
            outcome = await self._update(move, existing, move_date, profile, dry_run)
        if outcome.applied:
            await self._forward(owner_id, move_id, move_date, asked)
        return self._logged(outcome, started)

    @staticmethod
    def _logged(outcome: PlannerOutcome, started: float) -> PlannerOutcome:
        if outcome.applied:
            log_reconciled("planner_saved", outcome.planner, outcome.summary, started)
        return outcome

    async def _create(
        self, move: Move, move_date: date, profile: Profile, dry_run: bool
    ) -> PlannerOutcome:
        result, changes = await self._reconcile(move, move_date, profile, [])
        now = self._clock.now()
        planner = MovePlanner(
            move_id=move.id, owner_id=move.owner_id, move_date=move_date, profile=profile,
            version=1, catalog_version=self._catalog.get_catalog().version,
            created_at=now, updated_at=now,
        )  # fmt: skip
        if not dry_run:
            await self._planners.create(planner, changes.creates)
        return PlannerOutcome(planner, summarize(result), created=True, applied=not dry_run)

    async def _update(
        self, move: Move, existing: MovePlanner, move_date: date, profile: Profile, dry_run: bool
    ) -> PlannerOutcome:
        current = await self._items.list_items(move.owner_id, move.id)
        result, changes = await self._reconcile(move, move_date, profile, current)
        planner = replace(
            existing, move_date=move_date, profile=profile, version=existing.version + 1,
            catalog_version=self._catalog.get_catalog().version, updated_at=self._clock.now(),
        )  # fmt: skip
        if not dry_run:
            await self._planners.update(planner, existing.version, changes)
        return PlannerOutcome(planner, summarize(result), created=False, applied=not dry_run)


class RegenerateChecklist(_PlannerBase):
    async def execute(self, owner_id: UUID, move_id: UUID) -> PlannerOutcome:
        """Reconcilia con el catálogo y los hechos actuales (p. ej. tras calcular cajas)."""
        started = time.monotonic()
        move = await self._move(owner_id, move_id)
        existing = await self._planners.get(owner_id, move_id)
        if existing is None:
            raise PlannerNotFoundError
        current = await self._items.list_items(owner_id, move_id)
        result, changes = await self._reconcile(move, existing.move_date, existing.profile, current)
        planner = replace(
            existing, version=existing.version + 1,
            catalog_version=self._catalog.get_catalog().version, updated_at=self._clock.now(),
        )  # fmt: skip
        await self._planners.update(planner, existing.version, changes)
        summary = summarize(result)
        log_reconciled("planner_regenerated", planner, summary, started)
        return PlannerOutcome(planner, summary, created=False)


class GetPlanner:
    def __init__(self, moves: MoveReader, planners: PlannerRepository) -> None:
        self._moves, self._planners = moves, planners

    async def execute(self, owner_id: UUID, move_id: UUID) -> MovePlanner:
        if await self._moves.get(owner_id, move_id) is None:
            raise ResourceNotFoundError
        planner = await self._planners.get(owner_id, move_id)
        if planner is None:
            raise PlannerNotFoundError
        return planner


class DeletePlanner:
    def __init__(self, moves: MoveReader, planners: PlannerRepository) -> None:
        self._moves, self._planners = moves, planners

    async def execute(self, owner_id: UUID, move_id: UUID) -> None:
        if await self._moves.get(owner_id, move_id) is None:
            raise ResourceNotFoundError
        if not await self._planners.delete(owner_id, move_id):
            raise PlannerNotFoundError
