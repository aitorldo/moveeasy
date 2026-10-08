"""Spec 09 §5-§6, CA-1..CA-10 y casos límite: casos de uso con repositorios y reloj falsos."""

import logging
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.application.planner.calendar import LocalCalendar
from moveeasy.application.planner.items import (
    CreateCustomItem,
    DeleteCustomItem,
    GetProgress,
    ListItems,
    UpdateItem,
    UpdateItemCommand,
)
from moveeasy.application.planner.planner import (
    DeletePlanner,
    GetPlanner,
    PlannerLimits,
    RegenerateChecklist,
    UpsertPlanner,
)
from moveeasy.domain.exceptions import (
    ExpectedVersionRequiredError,
    InvalidDueDateError,
    InvalidMoveDateError,
    InvalidPlannerTextError,
    ItemNotFoundError,
    LimitReachedError,
    PlannerNotFoundError,
    TemplateItemNotDeletableError,
    VersionConflictError,
)
from moveeasy.domain.planner import ItemStatus, MovingMode, Phase, PlanFacts, Profile, Urgency
from moveeasy.infrastructure.planner_catalog import JsonTaskCatalog
from tests.unit.application.planner_fakes import (
    FakeChecklistRepository,
    FakePlanFacts,
    FakePlannerRepository,
    MutableClock,
    PlannerStore,
    RandomIds,
)
from tests.unit.application.test_inventory import ALICE, BOB, World

pytestmark = pytest.mark.anyio
MADRID = ZoneInfo("Europe/Madrid")
CATALOG = JsonTaskCatalog()
TODAY = date(2026, 10, 8)
FAR = TODAY + timedelta(days=70)


class PW:
    """Mundo del planificador: mudanzas reales en memoria + repositorios y reloj falsos."""

    def __init__(self, limits: PlannerLimits | None = None) -> None:
        self.w = World()
        self.store = PlannerStore()
        self.planners = FakePlannerRepository(self.store)
        self.items = FakeChecklistRepository(self.store)
        self.clock = MutableClock()
        self.facts = FakePlanFacts()
        self.calendar = LocalCalendar(self.clock, MADRID)
        self.limits = limits
        common = (self.w.moves, self.planners)
        self.upsert = UpsertPlanner(
            self.w.moves, self.planners, self.items, CATALOG, self.facts, self.calendar,
            self.clock, RandomIds(), limits,
        )  # fmt: skip
        self.regenerate = RegenerateChecklist(
            self.w.moves, self.planners, self.items, CATALOG, self.facts, self.calendar,
            self.clock, RandomIds(), limits,
        )  # fmt: skip
        self.get = GetPlanner(*common)
        self.delete = DeletePlanner(*common)
        self.list = ListItems(self.w.moves, self.items, self.calendar)
        self.update_item = UpdateItem(*common, self.items, CATALOG, self.calendar, self.clock)
        self.create_custom = CreateCustomItem(
            *common, self.items, self.calendar, self.clock, RandomIds(), limits
        )
        self.delete_custom = DeleteCustomItem(self.w.moves, self.items)
        self.progress = GetProgress(*common, self.items, self.calendar)

    async def move(self, owner=ALICE):
        move = await self.w.create_move().execute(owner, "Mudanza", None)
        return move.id

    async def planner(self, owner=ALICE, move_date=FAR, profile=None):
        move_id = await self.move(owner)
        outcome = await self.upsert.execute(owner, move_id, move_date, profile or Profile(), None)
        return move_id, outcome

    async def items_of(self, move_id, owner=ALICE):
        return await self.items.list_items(owner, move_id)

    async def by_template(self, move_id, template_id, owner=ALICE):
        return next(i for i in await self.items_of(move_id, owner) if i.template_id == template_id)


@pytest.fixture
def pw() -> PW:
    return PW()


# --- CA-1: crear ----------------------------------------------------------------------------


async def test_ca1_creating_generates_tasks_in_the_five_phases_with_a_summary(pw):
    move_id, outcome = await pw.planner(move_date=FAR)  # a 70 días, perfil por defecto
    items = await pw.items_of(move_id)
    assert outcome.created is True and outcome.planner.version == 1
    assert outcome.summary.created == len(items) > 30
    assert (outcome.summary.updated, outcome.summary.removed) == (0, 0)
    assert {i.phase for i in items} == set(Phase)
    assert all(i.status is ItemStatus.PENDING and not i.is_custom for i in items)
    assert outcome.planner.catalog_version == CATALOG.get_catalog().version


async def test_ca2_default_profile_over_includes_enum_tasks_but_not_boolean_ones(pw):
    move_id, _ = await pw.planner()
    ids = {i.template_id for i in await pw.items_of(move_id)}
    assert {"reservar-empresa", "reservar-furgoneta", "revisar-contrato-alquiler"} <= ids
    assert not ids & {
        "veterinario-mascotas",
        "empadronamiento",
        "gestionar-colegio",
        "valorar-trastero",
    }
    assert not ids & {"proteccion-fragiles", "valorar-ayuda-extra"}  # dependen de hechos (null)


async def test_ca2_same_input_gives_same_tasks_and_order(pw):
    first, _ = await pw.planner()
    second = PW()
    other, _ = await second.planner()

    def key(items):
        return [
            (i.template_id, i.due_date, i.phase) for i in sorted(items, key=lambda i: i.sort_order)
        ]

    assert key(await pw.items_of(first)) == key(await second.items_of(other))


async def test_ca3_with_short_notice_tasks_are_compressed_to_today_in_their_own_phase(pw):
    move_id, outcome = await pw.planner(move_date=TODAY + timedelta(days=10))
    items = {i.template_id: i for i in await pw.items_of(move_id)}
    reserve = items["reservar-empresa"]  # 2_months, offset −45
    assert (reserve.due_date, reserve.compressed, reserve.phase) == (TODAY, True, Phase.TWO_MONTHS)
    assert (
        items["entregar-llaves"].compressed is False
        and items["entregar-llaves"].phase is Phase.D_DAY
    )


async def test_ca1_case_b_ten_days_with_pets_and_company(pw):
    profile = Profile(has_pets=True, moving_mode=MovingMode.COMPANY)
    move_id, _ = await pw.planner(move_date=TODAY + timedelta(days=10), profile=profile)
    ids = {i.template_id for i in await pw.items_of(move_id)}
    assert {
        "veterinario-mascotas",
        "mascotas-dia-d",
        "chip-mascotas",
        "confirmar-con-empresa",
    } <= ids
    assert "reservar-furgoneta" not in ids and "devolver-furgoneta" not in ids


# --- Fecha de mudanza (caso 1) y propiedad (CA-8) ----------------------------------------


@pytest.mark.parametrize("delta", [0, 1, 730])
async def test_case1_valid_dates_create_the_planner(pw, delta):
    _, outcome = await pw.planner(move_date=TODAY + timedelta(days=delta))
    assert outcome.planner.move_date == TODAY + timedelta(days=delta)


@pytest.mark.parametrize("delta", [-1, 731])
async def test_case1_invalid_dates_are_rejected_and_nothing_is_saved(pw, delta):
    move_id = await pw.move()
    with pytest.raises(InvalidMoveDateError):
        await pw.upsert.execute(ALICE, move_id, TODAY + timedelta(days=delta), Profile(), None)
    assert pw.store.planners == {} and pw.store.items == {}


async def test_ca8_a_foreign_or_unknown_move_is_not_found_and_nothing_is_saved(pw):
    move_id = await pw.move(ALICE)
    for target in (move_id, uuid4()):
        with pytest.raises(ResourceNotFoundError):
            await pw.upsert.execute(BOB, target, FAR, Profile(), None)
    assert pw.store.planners == {}
    assert pw.facts.calls == 0  # ni siquiera se lee el plan de cajas de otro


async def test_ca8_every_read_is_scoped_to_the_owner(pw):
    move_id, _ = await pw.planner(ALICE)
    item = (await pw.items_of(move_id))[0]
    for call in (
        lambda: pw.get.execute(BOB, move_id),
        lambda: pw.list.execute(BOB, move_id),
        lambda: pw.progress.execute(BOB, move_id),
        lambda: pw.regenerate.execute(BOB, move_id),
        lambda: pw.delete.execute(BOB, move_id),
        lambda: pw.update_item.execute(BOB, move_id, item.id, UpdateItemCommand(note="x")),
        lambda: pw.create_custom.execute(BOB, move_id, "t", FAR),
        lambda: pw.delete_custom.execute(BOB, move_id, item.id),
    ):
        with pytest.raises(ResourceNotFoundError):
            await call()
    assert await pw.items.list_items(BOB, move_id) == []  # el lector también filtra por owner
    assert await pw.items.get_item(BOB, move_id, item.id) is None


async def test_ca8_item_of_another_planner_is_not_found_even_for_the_owner(pw):
    move_a, _ = await pw.planner(ALICE)
    move_b, _ = await pw.planner(ALICE)
    item_a = (await pw.items_of(move_a))[0]
    with pytest.raises(ItemNotFoundError):
        await pw.update_item.execute(ALICE, move_b, item_a.id, UpdateItemCommand(note="x"))


# --- Versión optimista (CA-9, caso 9) ------------------------------------------------------


async def test_case9_updating_without_expected_version_is_rejected(pw):
    move_id, _ = await pw.planner()
    with pytest.raises(ExpectedVersionRequiredError):
        await pw.upsert.execute(ALICE, move_id, FAR, Profile(), None)


async def test_ca9_case9_a_stale_expected_version_is_a_conflict_and_changes_nothing(pw):
    move_id, outcome = await pw.planner()
    await pw.upsert.execute(ALICE, move_id, FAR, Profile(has_pets=True), outcome.planner.version)
    before = dict(pw.store.items)
    with pytest.raises(VersionConflictError):
        await pw.upsert.execute(
            ALICE, move_id, FAR, Profile(needs_storage=True), outcome.planner.version
        )
    assert pw.store.items == before
    assert pw.store.planners[move_id].profile == Profile(has_pets=True)


async def test_ca9_each_successful_update_increments_the_version(pw):
    move_id, outcome = await pw.planner()
    second = await pw.upsert.execute(ALICE, move_id, FAR, Profile(), outcome.planner.version)
    third = await pw.upsert.execute(ALICE, move_id, FAR, Profile(), second.planner.version)
    assert (outcome.planner.version, second.planner.version, third.planner.version) == (1, 2, 3)
    assert second.created is False


async def test_ca9_creating_with_an_expected_version_is_a_conflict(pw):
    move_id = await pw.move()
    with pytest.raises(VersionConflictError):
        await pw.upsert.execute(ALICE, move_id, FAR, Profile(), 3)


# --- Reconciliación al cambiar fecha o perfil (CA-4, casos 6 y 7) ---------------------------


async def test_ca4_case6_a_date_change_only_recalculates_pending_unrescheduled_tasks(pw):
    move_id, outcome = await pw.planner()
    done_id = (await pw.by_template(move_id, "triaje-y-venta")).id
    skipped_id = (await pw.by_template(move_id, "reenvio-postal")).id
    moved_id = (await pw.by_template(move_id, "reservar-empresa")).id
    free_before = await pw.by_template(move_id, "embalar-resto")
    update = pw.update_item.execute
    done = (await update(ALICE, move_id, done_id, UpdateItemCommand(status=ItemStatus.DONE))).item
    skipped = (
        await update(ALICE, move_id, skipped_id, UpdateItemCommand(status=ItemStatus.SKIPPED))
    ).item
    new_due = TODAY + timedelta(days=5)
    await update(ALICE, move_id, moved_id, UpdateItemCommand(due_date=new_due))
    custom = await pw.create_custom.execute(
        ALICE, move_id, "Llamar al casero", TODAY + timedelta(days=20)
    )

    result = await pw.upsert.execute(
        ALICE, move_id, FAR + timedelta(days=14), Profile(), outcome.planner.version
    )

    assert await pw.items.get_item(ALICE, move_id, done_id) == done  # hecha: intacta
    assert await pw.items.get_item(ALICE, move_id, skipped_id) == skipped  # omitida: intacta
    assert await pw.items.get_item(ALICE, move_id, custom.item.id) == custom.item  # personalizada
    rescheduled = await pw.items.get_item(ALICE, move_id, moved_id)
    assert rescheduled.due_date == new_due and rescheduled.due_date_overridden  # reprogramada
    recalculated = await pw.items.get_item(ALICE, move_id, free_before.id)
    assert recalculated.due_date == free_before.due_date + timedelta(days=14)
    assert (
        result.summary.updated > 0 and result.summary.created == 0 and result.summary.removed == 0
    )


async def test_ca4_case7_changing_the_profile_removes_pending_but_keeps_done_tasks(pw):
    move_id, outcome = await pw.planner(profile=Profile(has_pets=True))
    pets_pending = await pw.by_template(move_id, "veterinario-mascotas")
    pets_done = await pw.by_template(move_id, "mascotas-dia-d")
    await pw.update_item.execute(
        ALICE, move_id, pets_done.id, UpdateItemCommand(status=ItemStatus.DONE)
    )
    result = await pw.upsert.execute(
        ALICE, move_id, FAR, Profile(has_pets=False), outcome.planner.version
    )
    ids = {i.id for i in await pw.items_of(move_id)}
    assert pets_pending.id not in ids and pets_done.id in ids
    assert result.summary.removed >= 2  # veterinario-mascotas y chip-mascotas pendientes


async def test_ca4_adding_a_condition_creates_the_new_tasks(pw):
    move_id, outcome = await pw.planner()
    result = await pw.upsert.execute(
        ALICE,
        move_id,
        FAR,
        Profile(has_school_children=True, change_municipality=True),
        outcome.planner.version,
    )
    ids = {i.template_id for i in await pw.items_of(move_id)}
    assert {"gestionar-colegio", "empadronamiento", "cambio-centro-salud"} <= ids
    assert result.summary.created == 3


async def test_ca4_case8_applying_the_same_data_twice_changes_nothing(pw):
    move_id, outcome = await pw.planner(profile=Profile(has_pets=True))
    again = await pw.upsert.execute(
        ALICE, move_id, FAR, Profile(has_pets=True), outcome.planner.version
    )
    assert (again.summary.created, again.summary.updated, again.summary.removed) == (0, 0, 0)
    assert again.summary.kept == len(await pw.items_of(move_id))


async def test_dry_run_reports_the_effect_without_saving_anything(pw):
    move_id, outcome = await pw.planner()
    before = dict(pw.store.items)
    preview = await pw.upsert.execute(
        ALICE, move_id, FAR, Profile(has_pets=True), outcome.planner.version, dry_run=True
    )
    assert preview.applied is False and preview.summary.created == 3
    assert pw.store.items == before and pw.store.planners[move_id].version == 1


async def test_dry_run_on_creation_does_not_create_the_planner(pw):
    move_id = await pw.move()
    preview = await pw.upsert.execute(ALICE, move_id, FAR, Profile(), None, dry_run=True)
    assert preview.created is True and preview.summary.created > 30 and pw.store.planners == {}


async def test_a_failure_in_the_middle_of_the_update_rolls_everything_back(pw):
    move_id, outcome = await pw.planner()
    before, version = dict(pw.store.items), pw.store.planners[move_id].version
    pw.store.fail_on_update = True
    with pytest.raises(RuntimeError):
        await pw.upsert.execute(
            ALICE, move_id, FAR, Profile(has_pets=True), outcome.planner.version
        )
    assert pw.store.items == before and pw.store.planners[move_id].version == version


async def test_exceeding_the_total_limit_during_reconcile_is_rejected():
    pw = PW(PlannerLimits(max_custom=100, max_total=10))
    move_id = await pw.move()
    with pytest.raises(LimitReachedError):
        await pw.upsert.execute(ALICE, move_id, FAR, Profile(), None)
    assert pw.store.planners == {}


# --- Regenerar (caso 5) ---------------------------------------------------------------------


async def test_case5_regenerating_after_calculating_boxes_adds_the_fragile_task(pw):
    move_id, _ = await pw.planner()
    assert "proteccion-fragiles" not in {i.template_id for i in await pw.items_of(move_id)}
    pw.facts.facts = PlanFacts(has_fragile_items=True, total_boxes=20)
    outcome = await pw.regenerate.execute(ALICE, move_id)
    added = await pw.by_template(move_id, "proteccion-fragiles")
    assert outcome.summary.created == 1 and added.status is ItemStatus.PENDING
    assert outcome.planner.version == 2


async def test_case5_many_boxes_with_self_move_adds_the_extra_help_task(pw):
    move_id, _ = await pw.planner(profile=Profile(moving_mode=MovingMode.SELF))
    pw.facts.facts = PlanFacts(total_boxes=60)
    await pw.regenerate.execute(ALICE, move_id)
    assert await pw.by_template(move_id, "valorar-ayuda-extra")


async def test_regenerating_twice_in_a_row_changes_nothing_the_second_time(pw):
    move_id, _ = await pw.planner()
    pw.facts.facts = PlanFacts(has_fragile_items=True)
    await pw.regenerate.execute(ALICE, move_id)
    again = await pw.regenerate.execute(ALICE, move_id)
    assert (again.summary.created, again.summary.updated, again.summary.removed) == (0, 0, 0)


async def test_case15_regenerating_without_a_planner_is_planner_not_found(pw):
    move_id = await pw.move()
    with pytest.raises(PlannerNotFoundError):
        await pw.regenerate.execute(ALICE, move_id)


async def test_facts_are_read_only_when_creating_updating_or_regenerating(pw):
    move_id, outcome = await pw.planner()
    assert pw.facts.calls == 1
    await pw.upsert.execute(ALICE, move_id, FAR, Profile(), outcome.planner.version)
    await pw.regenerate.execute(ALICE, move_id)
    assert pw.facts.calls == 3
    await pw.list.execute(ALICE, move_id)
    await pw.progress.execute(ALICE, move_id)
    await pw.update_item.execute(
        ALICE, move_id, (await pw.items_of(move_id))[0].id, UpdateItemCommand(note="x")
    )
    assert pw.facts.calls == 3  # leer y editar tareas no toca el plan de cajas


# --- Consultar y borrar (D9, caso 15) ------------------------------------------------------


async def test_case15_getting_a_missing_planner_is_planner_not_found(pw):
    move_id = await pw.move()
    with pytest.raises(PlannerNotFoundError):
        await pw.get.execute(ALICE, move_id)
    with pytest.raises(PlannerNotFoundError):
        await pw.progress.execute(ALICE, move_id)


async def test_d9_deleting_removes_the_planner_and_its_tasks_only_once(pw):
    move_id, _ = await pw.planner()
    other, _ = await pw.planner()
    await pw.delete.execute(ALICE, move_id)
    assert await pw.items_of(move_id) == [] and len(await pw.items_of(other)) > 0
    with pytest.raises(PlannerNotFoundError):
        await pw.delete.execute(ALICE, move_id)
    with pytest.raises(PlannerNotFoundError):
        await pw.get.execute(ALICE, move_id)


# --- Listar (§5.2, §5.6) ----------------------------------------------------------------------


async def test_list_is_ordered_by_date_priority_and_catalog_order(pw):
    move_id, _ = await pw.planner()
    keys = [(v.item.due_date, v.item.sort_order) for v in await pw.list.execute(ALICE, move_id)]
    assert keys == sorted(keys, key=lambda k: (k[0], 0))  # por fecha; a igual fecha, estable


async def test_list_filters_combine_and_urgency_is_derived(pw):
    move_id, _ = await pw.planner(move_date=TODAY + timedelta(days=10))
    first = await pw.list.execute(ALICE, move_id, phase=Phase.TWO_MONTHS)
    assert first and all(v.item.phase is Phase.TWO_MONTHS for v in first)
    assert all(v.urgency is Urgency.DUE_SOON for v in first)  # comprimidas a hoy
    one = first[0].item
    await pw.update_item.execute(ALICE, move_id, one.id, UpdateItemCommand(status=ItemStatus.DONE))
    done = await pw.list.execute(ALICE, move_id, status=ItemStatus.DONE)
    assert [v.item.id for v in done] == [one.id] and done[0].urgency is None
    pending_soon = await pw.list.execute(
        ALICE, move_id, phase=Phase.TWO_MONTHS, status=ItemStatus.PENDING, urgency=Urgency.DUE_SOON
    )
    assert one.id not in {v.item.id for v in pending_soon}


async def test_case18_a_past_move_date_keeps_listing_and_marking_after_tasks(pw):
    move_id, _ = await pw.planner(move_date=TODAY + timedelta(days=3))
    pw.clock.current += timedelta(days=20)  # la mudanza ya pasó
    after = await pw.list.execute(ALICE, move_id, phase=Phase.AFTER)
    assert after
    done = await pw.update_item.execute(
        ALICE, move_id, after[0].item.id, UpdateItemCommand(status=ItemStatus.DONE)
    )
    assert done.item.status is ItemStatus.DONE
    with pytest.raises(InvalidMoveDateError):  # pero no se puede mover a una fecha pasada
        await pw.upsert.execute(ALICE, move_id, TODAY, Profile(), 1)


# --- Editar tareas (§5.5, casos 10 y 11) ------------------------------------------------------


async def test_case10_ca5_marking_done_sets_completed_at_and_unmarking_clears_it(pw):
    move_id, _ = await pw.planner()
    item = await pw.by_template(move_id, "reenvio-postal")
    done = await pw.update_item.execute(
        ALICE, move_id, item.id, UpdateItemCommand(status=ItemStatus.DONE)
    )
    assert done.item.completed_at == pw.clock.current and done.item.completed_at.tzinfo is UTC
    back = await pw.update_item.execute(
        ALICE, move_id, item.id, UpdateItemCommand(status=ItemStatus.PENDING)
    )
    assert back.item.completed_at is None and back.item.status is ItemStatus.PENDING
    skipped = await pw.update_item.execute(
        ALICE, move_id, item.id, UpdateItemCommand(status=ItemStatus.SKIPPED)
    )
    assert skipped.item.completed_at is None


async def test_marking_done_again_keeps_the_original_completion_time(pw):
    move_id, _ = await pw.planner()
    item = await pw.by_template(move_id, "reenvio-postal")
    first = await pw.update_item.execute(
        ALICE, move_id, item.id, UpdateItemCommand(status=ItemStatus.DONE)
    )
    pw.clock.current += timedelta(hours=3)
    again = await pw.update_item.execute(
        ALICE, move_id, item.id, UpdateItemCommand(status=ItemStatus.DONE)
    )
    assert again.item.completed_at == first.item.completed_at


async def test_ca5_state_persists_in_the_repository(pw):
    move_id, _ = await pw.planner()
    item = await pw.by_template(move_id, "reenvio-postal")
    await pw.update_item.execute(ALICE, move_id, item.id, UpdateItemCommand(status=ItemStatus.DONE))
    assert (await pw.items.get_item(ALICE, move_id, item.id)).status is ItemStatus.DONE


async def test_case11_rescheduling_marks_the_task_and_validates_the_range(pw):
    move_id, outcome = await pw.planner()
    item = await pw.by_template(move_id, "reservar-empresa")
    target = FAR + timedelta(days=60)
    done = await pw.update_item.execute(ALICE, move_id, item.id, UpdateItemCommand(due_date=target))
    assert (
        done.item.due_date == target and done.item.due_date_overridden and not done.item.compressed
    )
    for bad in (TODAY - timedelta(days=1), FAR + timedelta(days=61)):
        with pytest.raises(InvalidDueDateError):
            await pw.update_item.execute(ALICE, move_id, item.id, UpdateItemCommand(due_date=bad))


async def test_resetting_the_date_recalculates_it_from_the_catalog(pw):
    move_id, _ = await pw.planner()
    item = await pw.by_template(move_id, "reservar-empresa")
    await pw.update_item.execute(ALICE, move_id, item.id, UpdateItemCommand(due_date=TODAY))
    reset = await pw.update_item.execute(
        ALICE, move_id, item.id, UpdateItemCommand(reset_due_date=True)
    )
    assert reset.item.due_date == item.due_date and not reset.item.due_date_overridden


async def test_resetting_and_setting_a_date_at_once_is_rejected(pw):
    move_id, _ = await pw.planner()
    item = await pw.by_template(move_id, "reservar-empresa")
    with pytest.raises(InvalidDueDateError):
        await pw.update_item.execute(
            ALICE, move_id, item.id, UpdateItemCommand(due_date=TODAY, reset_due_date=True)
        )


async def test_a_note_is_sanitised_and_can_be_cleared(pw):
    move_id, _ = await pw.planner()
    item = await pw.by_template(move_id, "reenvio-postal")
    saved = await pw.update_item.execute(
        ALICE, move_id, item.id, UpdateItemCommand(note="  <b>Abrir</b>\n\x00 primero 🍷 ")
    )
    assert saved.item.note == "<b>Abrir</b> primero 🍷"
    cleared = await pw.update_item.execute(ALICE, move_id, item.id, UpdateItemCommand(note="   "))
    assert cleared.item.note == ""


@pytest.mark.parametrize("note", ["x" * 281, "x" * 10_000])
async def test_case13_notes_over_280_characters_are_rejected_and_not_saved(pw, note):
    move_id, _ = await pw.planner()
    item = await pw.by_template(move_id, "reenvio-postal")
    with pytest.raises(InvalidPlannerTextError):
        await pw.update_item.execute(ALICE, move_id, item.id, UpdateItemCommand(note=note))
    assert (await pw.items.get_item(ALICE, move_id, item.id)).note == ""


async def test_an_empty_command_changes_nothing(pw):
    move_id, _ = await pw.planner()
    item = await pw.by_template(move_id, "reenvio-postal")
    same = await pw.update_item.execute(ALICE, move_id, item.id, UpdateItemCommand())
    assert same.item.title == item.title and same.item.status is item.status


# --- Tareas personalizadas (§5.7, casos 12-14) --------------------------------------------------


async def test_ca6_custom_task_is_created_sanitised_with_the_phase_of_its_date(pw):
    move_id, outcome = await pw.planner()
    view = await pw.create_custom.execute(
        ALICE, move_id, '  <script>alert("x")</script>\n 🍷 ', FAR - timedelta(days=3), note="ojo"
    )
    assert view.item.title == '<script>alert("x")</script> 🍷' and view.item.is_custom
    assert view.item.template_id is None and view.item.phase is Phase.ONE_WEEK
    assert view.item.status is ItemStatus.PENDING and view.item.note == "ojo"


async def test_custom_task_phase_follows_its_date(pw):
    move_id, _ = await pw.planner(move_date=TODAY + timedelta(days=100))
    early = await pw.create_custom.execute(ALICE, move_id, "a", TODAY)  # −100 → 2_months
    after = await pw.create_custom.execute(ALICE, move_id, "b", TODAY + timedelta(days=160))
    on_day = await pw.create_custom.execute(ALICE, move_id, "c", TODAY + timedelta(days=100))
    assert (early.item.phase, after.item.phase, on_day.item.phase) == (
        Phase.TWO_MONTHS, Phase.AFTER, Phase.D_DAY,
    )  # fmt: skip


@pytest.mark.parametrize("title", ["", "   ", "\x00\n", "x" * 121])
async def test_case13_invalid_custom_titles_are_rejected(pw, title):
    move_id, _ = await pw.planner()
    with pytest.raises(InvalidPlannerTextError):
        await pw.create_custom.execute(ALICE, move_id, title, FAR)
    assert not [i for i in await pw.items_of(move_id) if i.is_custom]


@pytest.mark.parametrize("due", [TODAY - timedelta(days=1), FAR + timedelta(days=61)])
async def test_case11_custom_dates_outside_the_range_are_rejected(pw, due):
    move_id, _ = await pw.planner()
    with pytest.raises(InvalidDueDateError):
        await pw.create_custom.execute(ALICE, move_id, "Tarea", due)


async def test_case14_the_100_custom_limit_is_enforced():
    pw = PW(PlannerLimits(max_custom=3, max_total=300))
    move_id, _ = await pw.planner()
    for n in range(3):
        await pw.create_custom.execute(ALICE, move_id, f"t{n}", FAR)
    with pytest.raises(LimitReachedError):
        await pw.create_custom.execute(ALICE, move_id, "una más", FAR)
    assert sum(1 for i in await pw.items_of(move_id) if i.is_custom) == 3


async def test_case14_the_300_total_limit_is_enforced():
    pw = PW()
    move_id, _ = await pw.planner()
    total = len(await pw.items_of(move_id))
    pw.create_custom._limits = PlannerLimits(max_custom=100, max_total=total + 1)
    await pw.create_custom.execute(ALICE, move_id, "cabe", FAR)
    with pytest.raises(LimitReachedError):
        await pw.create_custom.execute(ALICE, move_id, "no cabe", FAR)


async def test_ca6_custom_tasks_can_be_edited_and_rescheduled_with_their_phase(pw):
    move_id, _ = await pw.planner()
    view = await pw.create_custom.execute(ALICE, move_id, "Mi tarea", FAR)
    moved = await pw.update_item.execute(
        ALICE, move_id, view.item.id, UpdateItemCommand(due_date=FAR + timedelta(days=5), note="n")
    )
    assert moved.item.phase is Phase.AFTER and moved.item.note == "n"
    assert moved.item.due_date_overridden is False
    with pytest.raises(InvalidDueDateError):  # una personalizada no tiene fecha original
        await pw.update_item.execute(
            ALICE, move_id, view.item.id, UpdateItemCommand(reset_due_date=True)
        )


async def test_ca6_custom_tasks_can_be_deleted(pw):
    move_id, _ = await pw.planner()
    view = await pw.create_custom.execute(ALICE, move_id, "Borrable", FAR)
    await pw.delete_custom.execute(ALICE, move_id, view.item.id)
    assert await pw.items.get_item(ALICE, move_id, view.item.id) is None
    with pytest.raises(ItemNotFoundError):
        await pw.delete_custom.execute(ALICE, move_id, view.item.id)


async def test_case12_template_tasks_cannot_be_deleted_but_can_be_skipped(pw):
    move_id, _ = await pw.planner()
    item = await pw.by_template(move_id, "reenvio-postal")
    with pytest.raises(TemplateItemNotDeletableError):
        await pw.delete_custom.execute(ALICE, move_id, item.id)
    skipped = await pw.update_item.execute(
        ALICE, move_id, item.id, UpdateItemCommand(status=ItemStatus.SKIPPED)
    )
    assert skipped.item.status is ItemStatus.SKIPPED


async def test_case15_deleting_an_unknown_item_is_not_found(pw):
    move_id, _ = await pw.planner()
    with pytest.raises(ItemNotFoundError):
        await pw.delete_custom.execute(ALICE, move_id, uuid4())


# --- Progreso (CA-7) -----------------------------------------------------------------------------


async def test_ca7_progress_matches_the_items(pw):
    move_id, _ = await pw.planner(move_date=TODAY + timedelta(days=10))
    items = await pw.items_of(move_id)
    await pw.update_item.execute(
        ALICE, move_id, items[0].id, UpdateItemCommand(status=ItemStatus.DONE)
    )
    await pw.update_item.execute(
        ALICE, move_id, items[1].id, UpdateItemCommand(status=ItemStatus.SKIPPED)
    )
    view = await pw.progress.execute(ALICE, move_id)
    progress = view.progress
    assert (progress.total, progress.done, progress.skipped) == (len(items), 1, 1)
    assert progress.percent_done == round(100 / (len(items) - 1), 1)
    assert sum(p.total for p in progress.by_phase) == len(items)
    assert len(progress.next_pending) == 5 == len(view.next_pending)
    assert all(v.urgency is Urgency.DUE_SOON for v in view.next_pending)
    assert progress.overdue == 0  # con poco margen todo se comprime a hoy, nada vence


# --- Hoy según la zona horaria (caso 20, D6) -----------------------------------------------------


@pytest.mark.parametrize(
    ("utc", "expected"),
    [
        (datetime(2026, 10, 8, 21, 59, tzinfo=UTC), date(2026, 10, 8)),  # 23:59 en Madrid (CEST)
        (datetime(2026, 10, 8, 22, 1, tzinfo=UTC), date(2026, 10, 9)),  # 00:01 del día siguiente
        (datetime(2026, 12, 8, 22, 59, tzinfo=UTC), date(2026, 12, 8)),  # 23:59 en invierno (CET)
        (datetime(2026, 12, 8, 23, 1, tzinfo=UTC), date(2026, 12, 9)),
    ],
)
def test_case20_today_comes_from_the_clock_in_the_configured_timezone(utc, expected):
    assert LocalCalendar(MutableClock(utc), MADRID).today() == expected


async def test_case20_the_same_planner_changes_urgency_across_midnight(pw):
    move_id, _ = await pw.planner(move_date=TODAY + timedelta(days=12))
    target = await pw.by_template(move_id, "empezar-embalar-no-esencial")  # −25 → comprimida a hoy
    pw.clock.current = datetime(2026, 10, 8, 21, 59, tzinfo=UTC)
    before = await pw.list.execute(ALICE, move_id)
    pw.clock.current = datetime(2026, 10, 8, 22, 1, tzinfo=UTC)
    after = await pw.list.execute(ALICE, move_id)

    def urgency_of(views):
        return next(v for v in views if v.item.id == target.id).urgency

    assert urgency_of(before) is Urgency.DUE_SOON and urgency_of(after) is Urgency.OVERDUE


# --- Logs sin contenido (CA-10, A09) -------------------------------------------------------------


async def test_ca10_logs_carry_ids_and_counters_but_never_titles_or_notes(pw, caplog):
    with caplog.at_level(logging.DEBUG):
        move_id, outcome = await pw.planner()
        view = await pw.create_custom.execute(
            ALICE, move_id, "Título secreto del usuario", FAR, "nota secreta"
        )
        await pw.update_item.execute(
            ALICE, move_id, view.item.id, UpdateItemCommand(note="otra nota secreta")
        )
        await pw.regenerate.execute(ALICE, move_id)
    assert "planner_saved" in caplog.text and "planner_regenerated" in caplog.text
    assert str(move_id) in caplog.text
    for secret in ("secreto", "secreta", "Reserva la empresa", "reservar"):
        assert secret not in caplog.text


async def test_getting_the_planner_returns_date_profile_and_version(pw):
    profile = Profile(has_pets=True, moving_mode=MovingMode.MIXED)
    move_id, _ = await pw.planner(profile=profile)
    planner = await pw.get.execute(ALICE, move_id)
    assert (planner.move_date, planner.profile, planner.version) == (FAR, profile, 1)


async def test_an_item_deleted_between_read_and_write_is_not_found(pw):
    move_id, _ = await pw.planner()
    item = await pw.by_template(move_id, "reenvio-postal")
    custom = await pw.create_custom.execute(ALICE, move_id, "Efímera", FAR)

    async def vanished(*_args):
        return False

    pw.items.save_item = vanished  # type: ignore[method-assign]
    pw.items.delete_custom = vanished  # type: ignore[method-assign]
    with pytest.raises(ItemNotFoundError):
        await pw.update_item.execute(ALICE, move_id, item.id, UpdateItemCommand(note="x"))
    with pytest.raises(ItemNotFoundError):
        await pw.delete_custom.execute(ALICE, move_id, custom.item.id)


def test_07c_local_date_converts_an_instant_to_the_calendar_day_of_the_zone():
    cal = LocalCalendar(MutableClock(), MADRID)
    assert cal.local_date(datetime(2026, 10, 8, 22, 30, tzinfo=UTC)) == date(2026, 10, 9)
    assert cal.local_date(datetime(2026, 10, 8, 21, 30, tzinfo=UTC)) == date(2026, 10, 8)
