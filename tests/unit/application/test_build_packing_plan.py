"""Spec 06 §7, RN-16..RN-21: caso de uso BuildPackingPlan con repositorios en memoria."""

from decimal import Decimal
from uuid import uuid4

import pytest

from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.application.inventory import InventoryLimits, ProposalItem, UpdateItemCommand
from moveeasy.domain.box_allocation import OutsideReason
from moveeasy.domain.enums import ContentLevel, ImportMode, PackingWarning, RoomType
from moveeasy.domain.exceptions import PlanTooLargeError
from moveeasy.domain.plan_calculator import EstimateStatus
from moveeasy.infrastructure.packing_rules import JsonPackingRulesRepository
from tests.unit.application.test_inventory import ALICE, BOB, World, add_cmd

pytestmark = pytest.mark.anyio
RULES = JsonPackingRulesRepository()
BIG_LIMITS = InventoryLimits(max_moves=5, max_rooms_per_move=30, max_items_per_room=300)


def use_case(w: World, max_boxes=5000) -> BuildPackingPlan:
    return BuildPackingPlan(w.moves, w.rooms, w.items, w.catalog, RULES, max_boxes=max_boxes)


async def add(w, room, key, qty=1, **kw):
    return await w.add_item().execute(add_cmd(room, key, qty, **kw))


def box_count(room_plan) -> int:
    return sum(room_plan.boxes_by_size.values())


@pytest.fixture
def w() -> World:
    return World(limits=BIG_LIMITS)


async def test_plan_groups_boxable_objects_by_room_and_marks_estimated_content(w):
    move, room = await w.setup()
    await add(w, room, "armario_2_puertas")  # mueble: 0,30 m³ de ropa estimada
    await add(w, room, "estanteria")  # mueble: 0,20 m³ de libros estimados…
    await add(w, room, "libro", 100)  # …que sustituyen 100 libros reales
    view = await use_case(w).execute(ALICE, move.id)
    (rp,) = view.plan.rooms
    assert rp.room_key == str(room.id) and rp.label == "Salón"
    statuses = {line.kind.value: line.status for line in rp.estimated_lines}
    assert statuses["ropa"] is EstimateStatus.ESTIMATED  # nada la sustituye
    assert statuses["libros"] is EstimateStatus.REPLACED  # el estimado de libros se sustituye
    books = [line for b in rp.boxes for line in b.lines if line.label == "Libro"]
    assert sum(line.quantity for line in books) == 100
    assert view.omitted_rooms == ()


async def test_empty_rooms_are_omitted_and_reported(w):
    move, room = await w.setup()
    empty = await w.create_room().execute(ALICE, move.id, "Vacía", RoomType.TRASTERO)
    await add(w, room, "libro", 10)
    view = await use_case(w).execute(ALICE, move.id)
    assert [r.room_key for r in view.plan.rooms] == [str(room.id)]
    assert [r.id for r in view.omitted_rooms] == [empty.id]


async def test_a_move_where_every_room_is_empty_gives_an_empty_plan(w):
    move, _ = await w.setup()
    view = await use_case(w).execute(ALICE, move.id)
    assert view.plan.rooms == () and PackingWarning.EMPTY_PLAN in view.plan.warnings
    assert view.plan.total_volume == 0 and len(view.omitted_rooms) == 1


async def test_room_filter_restricts_the_plan_and_rejects_foreign_rooms(w):
    move, room = await w.setup()
    other = await w.create_room().execute(ALICE, move.id, "Otra", RoomType.OTRO)
    await add(w, room, "libro", 10)
    await add(w, other, "libro", 20)
    only = await use_case(w).execute(ALICE, move.id, room.id)
    assert [r.room_key for r in only.plan.rooms] == [str(room.id)] and only.omitted_rooms == ()
    other_move = await w.create_move().execute(ALICE, "Otra mudanza", None)
    other_room = await w.create_room().execute(ALICE, other_move.id, "X", RoomType.OTRO)
    with pytest.raises(ResourceNotFoundError):
        await use_case(w).execute(ALICE, move.id, other_room.id)  # sala de otra mudanza
    with pytest.raises(ResourceNotFoundError):
        await use_case(w).execute(ALICE, move.id, uuid4())


async def test_foreign_move_is_404(w):
    move, room = await w.setup()
    await add(w, room, "libro", 10)
    with pytest.raises(ResourceNotFoundError):
        await use_case(w).execute(BOB, move.id)


async def test_provisional_and_outside_objects_are_reported_apart(w):
    move, room = await w.setup()
    await w.importer().execute(
        ALICE,
        room.id,
        ImportMode.ADD,
        [ProposalItem(None, "Sin medidas", 1), ProposalItem("libro", "Libros", 30)],
    )
    view = await use_case(w).execute(ALICE, move.id)
    assert view.plan.rooms[0].outside == ()  # el sin catalogar no es embalable (aún)
    assert view.plan.provisional_count == 1 and view.plan.provisional_volume == Decimal(0)
    pending = next(i for i in await w.items.list_by_room(ALICE, room.id) if i.is_provisional)
    await w.update_item().execute(UpdateItemCommand(ALICE, pending.id, {"boxable": True}))
    view = await use_case(w).execute(ALICE, move.id)
    assert [(o.name, o.reason) for o in view.plan.rooms[0].outside] == [
        ("Sin medidas", OutsideReason.NO_VOLUME)
    ]


async def test_content_level_only_scales_the_estimated_content(w):
    move, room = await w.setup()
    await add(w, room, "armario_2_puertas")
    normal = await use_case(w).execute(ALICE, move.id, content_level=ContentLevel.NORMAL)
    low = await use_case(w).execute(ALICE, move.id, content_level=ContentLevel.MINIMALISTA)
    assert box_count(low.plan.rooms[0]) < box_count(normal.plan.rooms[0])
    assert low.plan.content_level is ContentLevel.MINIMALISTA


async def test_the_box_limit_applies(w):
    move, room = await w.setup()
    await add(w, room, "libro", 1000)  # 34 cajas pequeñas
    with pytest.raises(PlanTooLargeError):
        await use_case(w, max_boxes=10).execute(ALICE, move.id)


async def test_plan_is_computed_on_demand_and_follows_inventory_edits(w):
    move, room = await w.setup()
    item = await add(w, room, "libro", 30)
    before = await use_case(w).execute(ALICE, move.id)
    await w.update_item().execute(UpdateItemCommand(ALICE, item.id, {"quantity": 600}))
    after = await use_case(w).execute(ALICE, move.id)
    assert box_count(before.plan.rooms[0]) < box_count(after.plan.rooms[0])
    assert await use_case(w).execute(ALICE, move.id) == after  # determinista
