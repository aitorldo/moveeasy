"""Spec 11 D10 y AC-07: el resumen sale del caso de uso REAL del plan de cajas, sin recalcularlo."""

import pytest

from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.domain.enums import ContentLevel, RoomType
from moveeasy.domain.exceptions import InvalidInventoryError, NoInventoryError
from moveeasy.infrastructure.packing_rules import JsonPackingRulesRepository
from moveeasy.infrastructure.plan_summary import PackingPlanSummaryProvider
from tests.unit.application.test_inventory import ALICE, BOB, World, add_cmd

pytestmark = pytest.mark.anyio
RULES = JsonPackingRulesRepository()


def build(w: World, max_boxes: int = 5000) -> BuildPackingPlan:
    return BuildPackingPlan(w.moves, w.rooms, w.items, w.catalog, RULES, max_boxes=max_boxes)


def provider(w: World, max_boxes: int = 5000) -> PackingPlanSummaryProvider:
    return PackingPlanSummaryProvider(build(w, max_boxes))


async def test_ac07_a_move_without_objects_is_no_inventory():
    w = World()
    move, _ = await w.setup()
    with pytest.raises(NoInventoryError):
        await provider(w).get_summary(ALICE, move.id)


async def test_the_summary_is_exactly_what_the_existing_plan_says():
    w = World()
    move, room = await w.setup()
    await w.add_item().execute(add_cmd(room, "libro", 100))
    kitchen = await w.create_room().execute(ALICE, move.id, "Cocina", RoomType.COCINA)
    await w.add_item().execute(add_cmd(kitchen, "vaso_copa", 12))
    summary = await provider(w).get_summary(ALICE, move.id)
    plan = (await build(w).execute(ALICE, move.id, None, ContentLevel.NORMAL)).plan
    assert summary.volume_m3 == plan.total_volume and summary.volume_m3 > 0
    assert summary.fragile_boxes == plan.fragile_boxes > 0
    assert summary.total_boxes == sum(plan.boxes_to_buy.values())
    boxes = {k: v for k, v in summary.quantities.items() if k.startswith("caja_")}
    assert sum(boxes.values()) == summary.total_boxes
    for line in plan.materials:  # cantidades de materiales: las del plan, tal cual
        assert summary.quantities[line.material.value] == line.quantity


async def test_quantities_use_the_plan_material_codes_and_omit_zeros():
    w = World()
    move, room = await w.setup()
    await w.add_item().execute(add_cmd(room, "libro", 100))
    quantities = (await provider(w).get_summary(ALICE, move.id)).quantities
    assert set(quantities) <= {
        "caja_pequena", "caja_mediana", "caja_grande", "cinta_adhesiva", "rotulador", "etiqueta",
        "plastico_burbuja", "papel_embalar", "film_estirable", "manta_proteccion", "cantonera",
    }  # fmt: skip
    assert all(q > 0 for q in quantities.values()) and "cinta_adhesiva" in quantities


async def test_case24_the_summary_follows_the_current_inventory_on_every_call():
    w = World()
    move, room = await w.setup()
    await w.add_item().execute(add_cmd(room, "libro", 10))
    first = await provider(w).get_summary(ALICE, move.id)
    await w.add_item().execute(add_cmd(room, "libro", 900))
    second = await provider(w).get_summary(ALICE, move.id)
    assert second.volume_m3 > first.volume_m3 and second.total_boxes > first.total_boxes


async def test_case22_another_users_move_is_not_found_never_their_data():
    w = World()
    move, room = await w.setup()
    await w.add_item().execute(add_cmd(room, "libro", 100))
    with pytest.raises(ResourceNotFoundError):
        await provider(w).get_summary(BOB, move.id)


async def test_a_plan_over_the_box_limit_is_reported_not_swallowed():
    w = World()
    move, room = await w.setup()
    await w.add_item().execute(add_cmd(room, "libro", 900))
    with pytest.raises(InvalidInventoryError):
        await provider(w, max_boxes=1).get_summary(ALICE, move.id)


async def test_estimated_items_flag_comes_from_the_plan_warning():
    w = World()
    move, room = await w.setup()
    await w.add_item().execute(add_cmd(room, "libro", 100))
    summary = await provider(w).get_summary(ALICE, move.id)
    assert summary.has_estimated_items is False and summary.provisional_count == 0
