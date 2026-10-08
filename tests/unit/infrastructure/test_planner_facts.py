"""Spec 09 §4, §7 y caso 5: los hechos del plan salen del caso de uso real de cajas."""

import pytest

from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.domain.enums import RoomType
from moveeasy.domain.planner import PlanFacts
from moveeasy.infrastructure.packing_rules import JsonPackingRulesRepository
from moveeasy.infrastructure.planner_facts import PackingPlanFactsProvider
from tests.unit.application.test_inventory import ALICE, BOB, World, add_cmd

pytestmark = pytest.mark.anyio
RULES = JsonPackingRulesRepository()


def provider(w: World, max_boxes: int = 5000) -> PackingPlanFactsProvider:
    plan = BuildPackingPlan(w.moves, w.rooms, w.items, w.catalog, RULES, max_boxes=max_boxes)
    return PackingPlanFactsProvider(plan)


async def test_case5_a_move_without_objects_has_no_facts():
    w = World()
    move, _ = await w.setup()
    assert await provider(w).get_facts(ALICE, move.id) == PlanFacts()


async def test_facts_report_the_box_count_and_fragile_boxes():
    w = World()
    move, room = await w.setup()
    await w.add_item().execute(add_cmd(room, "libro", 100))
    facts = await provider(w).get_facts(ALICE, move.id)
    assert facts.total_boxes is not None and facts.total_boxes >= 1
    kitchen = await w.create_room().execute(ALICE, move.id, "Cocina", RoomType.COCINA)
    await w.add_item().execute(add_cmd(kitchen, "vaso_copa", 12))
    with_glass = await provider(w).get_facts(ALICE, move.id)
    assert with_glass.has_fragile_items is True
    assert with_glass.total_boxes > facts.total_boxes


async def test_facts_follow_the_current_inventory_on_every_call():
    w = World()
    move, room = await w.setup()
    await w.add_item().execute(add_cmd(room, "libro", 10))
    first = await provider(w).get_facts(ALICE, move.id)
    await w.add_item().execute(add_cmd(room, "libro", 900))
    assert (await provider(w).get_facts(ALICE, move.id)).total_boxes > first.total_boxes


async def test_a_foreign_or_unknown_move_gives_no_facts_instead_of_failing():
    w = World()
    move, room = await w.setup()
    await w.add_item().execute(add_cmd(room, "libro", 100))
    assert await provider(w).get_facts(BOB, move.id) == PlanFacts()  # jamás los datos de otro


async def test_a_plan_over_the_box_limit_gives_no_facts_instead_of_failing():
    w = World()
    move, room = await w.setup()
    await w.add_item().execute(add_cmd(room, "libro", 900))
    assert await provider(w, max_boxes=1).get_facts(ALICE, move.id) == PlanFacts()
