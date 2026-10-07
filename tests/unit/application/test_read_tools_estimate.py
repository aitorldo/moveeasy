"""`explain_box_estimate` (spec 07b RT-01, D-B5, AC-02): la salida COINCIDE con el caso de uso."""

from decimal import Decimal
from uuid import uuid4

import pytest

from moveeasy.application.assistant.read_tools.estimate import ExplainBoxEstimate, method_notes
from moveeasy.application.assistant.read_tools.support import ToolLimits, invalid_args, not_found
from moveeasy.application.assistant.tools import ToolContext, ToolSuccess
from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.application.inventory import InventoryLimits
from moveeasy.domain.box_allocation import BOX_ORDER
from moveeasy.domain.enums import ContentLevel, RoomType
from moveeasy.infrastructure.packing_rules import JsonPackingRulesRepository
from tests.unit.application.test_inventory import ALICE, BOB, World, add_cmd

pytestmark = pytest.mark.anyio
RULES = JsonPackingRulesRepository()


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Env:
    def __init__(self) -> None:
        self.w = World(limits=InventoryLimits(5, 30, 300))
        w = self.w
        self.plan = BuildPackingPlan(w.moves, w.rooms, w.items, w.catalog, RULES, max_boxes=5000)
        self.tool = ExplainBoxEstimate(w.moves, w.rooms, self.plan, RULES, ToolLimits())

    async def add(self, room, key, qty=1, owner=ALICE, **kw):
        return await self.w.add_item().execute(add_cmd(room, key, qty, owner=owner, **kw))

    async def home(self, owner=ALICE):
        move, salon = await self.w.setup(owner)
        kitchen = await self.w.create_room().execute(owner, move.id, "Cocina", RoomType.COCINA)
        await self.add(salon, "armario_2_puertas", owner=owner)
        await self.add(salon, "estanteria", owner=owner)
        await self.add(salon, "libro", 200, owner=owner)
        await self.add(salon, "vajilla_juego", 2, owner=owner)
        await self.add(salon, "sofa_3_plazas", owner=owner)
        await self.add(kitchen, "vaso_copa", 24, owner=owner)
        return move, salon, kitchen


def ctx(user=ALICE) -> ToolContext:
    return ToolContext(user, "req-test")


def m3(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01")))


@pytest.mark.parametrize("level", list(ContentLevel))
async def test_the_explanation_matches_the_packing_plan_use_case_for_the_whole_move(level):
    """AC-02: las cifras coinciden EXACTAMENTE con las de la pantalla del plan."""
    env = Env()
    move, *_ = await env.home()
    result = await env.tool.execute(ctx(), {"content_level": level.value})
    plan = (await env.plan.execute(ALICE, move.id, content_level=level)).plan
    assert isinstance(result, ToolSuccess)
    data = result.data
    assert data["scope"] == "move" and data["room_name"] is None
    assert data["total_volume_m3"] == m3(plan.total_volume)
    assert data["boxed_volume_m3"] == m3(plan.boxed_volume)
    assert data["outside_boxes_volume_m3"] == m3(plan.furniture_volume)
    assert data["boxes"]["to_buy_by_size"] == {s.value: plan.boxes_to_buy[s] for s in BOX_ORDER}
    assert data["boxes"]["to_buy_total"] == sum(plan.boxes_to_buy.values())
    assert data["boxes"]["fragile_boxes"] == plan.fragile_boxes
    raw = {s: sum(r.boxes_by_size[s] for r in plan.rooms) for s in BOX_ORDER}
    assert data["boxes"]["calculated_by_size"] == {s.value: raw[s] for s in BOX_ORDER}
    assert data["boxes"]["calculated_total"] == sum(raw.values())
    assert data["assumptions"]["content_level"] == level.value
    assert data["assumptions"]["rules_version"] == plan.rules_version
    assert data["assumptions"]["catalog_version"] == plan.catalog_version
    assert data["pending_review"] == {"count": 0, "volume_m3": "0.00"}
    assert data["warnings"] == sorted(w.value for w in plan.warnings)


async def test_the_breakdown_adds_up_to_the_plan_estimated_lines():
    env = Env()
    move, *_ = await env.home()
    data = (await env.tool.execute(ctx(), {})).data
    plan = (await env.plan.execute(ALICE, move.id)).plan
    for row in data["breakdown"]:
        lines = [
            ln
            for r in plan.rooms
            for ln in r.estimated_lines
            if ln.kind.value == row["content_kind"]
        ]
        assert Decimal(row["estimated_m3"]) == sum(ln.estimated for ln in lines).quantize(
            Decimal("0.01")
        )
        assert Decimal(row["inventoried_m3"]) == sum(ln.inventoried for ln in lines).quantize(
            Decimal("0.01")
        )
        assert Decimal(row["remaining_estimated_m3"]) == sum(ln.remaining for ln in lines).quantize(
            Decimal("0.01")
        )
    kinds = {row["content_kind"]: row["status"] for row in data["breakdown"]}
    assert kinds["libros"] == "deducted"  # 200 libros reales sustituyen el estimado de libros
    assert "ropa" in kinds and kinds["ropa"] == "estimated"
    assert [row["content_kind"] for row in data["breakdown"]] == sorted(kinds)


async def test_the_per_room_scope_matches_the_use_case_filtered_by_room():
    env = Env()
    move, salon, kitchen = await env.home()
    data = (await env.tool.execute(ctx(), {"room_id": str(salon.id)})).data
    plan = (await env.plan.execute(ALICE, move.id, salon.id)).plan
    assert data["scope"] == "room" and data["room_name"] == "Salón"
    assert data["boxes"]["to_buy_total"] == sum(plan.boxes_to_buy.values())
    assert data["total_volume_m3"] == m3(plan.total_volume)
    assert [r["room_name"] for r in data["rooms"]] == ["Salón"]
    other = (await env.tool.execute(ctx(), {"room_id": str(kitchen.id)})).data
    assert other["room_name"] == "Cocina" and other["total_volume_m3"] != data["total_volume_m3"]


async def test_the_assumptions_are_the_real_packing_rules():
    env = Env()
    await env.home()
    assumptions = (await env.tool.execute(ctx(), {})).data["assumptions"]
    rules = RULES.get_rules()
    assert Decimal(assumptions["fill_factor"]) == rules.fill_factor
    assert Decimal(assumptions["safety_margin"]) == rules.safety_margin
    assert Decimal(assumptions["level_multiplier"]) == rules.level_multipliers[ContentLevel.NORMAL]
    for size in BOX_ORDER:
        assert assumptions["box_volume_m3"][size.value] == m3(rules.boxes[size].volume_m3)
        assert assumptions["usable_capacity_m3"][size.value] == m3(
            rules.boxes[size].volume_m3 * rules.fill_factor
        )


async def test_the_method_text_is_fixed_and_quotes_the_real_assumptions():
    rules = RULES.get_rules()
    notes = method_notes(rules, ContentLevel.ABUNDANTE)
    joined = " ".join(notes)
    assert "85 %" in joined and "10 %" in joined and "«abundante»" in joined and "×1.5" in joined
    assert method_notes(rules, ContentLevel.ABUNDANTE) == notes  # determinista
    assert "Cajas a comprar = cajas calculadas" in joined


async def test_pending_review_objects_are_reported_not_hidden():
    env = Env()
    move, salon, _ = await env.home()
    from moveeasy.application.inventory import ProposalItem
    from moveeasy.domain.enums import ImportMode

    await env.w.importer().execute(
        ALICE, salon.id, ImportMode.ADD, [ProposalItem(None, "Cosa rara", 2)]
    )
    data = (await env.tool.execute(ctx(), {})).data
    plan = (await env.plan.execute(ALICE, move.id)).plan
    assert data["pending_review"]["count"] == plan.provisional_count >= 1


async def test_users_without_data_get_an_empty_explanation_not_an_error():
    env = Env()
    result = await env.tool.execute(ctx(), {})
    assert isinstance(result, ToolSuccess) and result.data["scope"] is None
    move, _ = await env.w.setup()  # mudanza con una habitación vacía
    data = (await env.tool.execute(ctx(), {})).data
    assert data["boxes"]["to_buy_total"] == 0 and data["rooms_without_objects"] == ["Salón"]
    assert "EMPTY_PLAN" in data["warnings"]


async def test_foreign_and_unknown_ids_are_the_same_not_found():
    env = Env()
    await env.home(ALICE)
    bob_move, bob_room, _ = await env.home(BOB)
    assert await env.tool.execute(ctx(ALICE), {"room_id": str(bob_room.id)}) is not_found
    assert await env.tool.execute(ctx(ALICE), {"move_id": str(bob_move.id)}) is not_found
    assert await env.tool.execute(ctx(ALICE), {"room_id": str(uuid4())}) is not_found
    assert await env.tool.execute(ctx(ALICE), {"move_id": str(uuid4())}) is not_found
    mine = await env.tool.execute(ctx(ALICE), {})
    assert "Bob" not in repr(mine.data)


@pytest.mark.parametrize(
    "args",
    [
        {"content_level": "x"},
        {"room_id": "x"},
        {"move_id": 3},
        {"include_small": True},
        {"manual_adjustments": []},
        {"user_id": str(ALICE)},
    ],
)
async def test_unknown_or_malformed_arguments_are_rejected(args):
    assert await Env().tool.execute(ctx(), args) is invalid_args


async def test_the_spec_is_closed_and_never_declares_the_user():
    spec = Env().tool.spec
    assert spec.name == "explain_box_estimate"
    assert spec.input_schema["additionalProperties"] is False
    assert set(spec.input_schema["properties"]) == {"move_id", "room_id", "content_level"}
