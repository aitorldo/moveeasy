"""`list_boxes`, `get_box_contents` y `list_fragile_items` (spec 07b §10.1, AC-03, AC-04, AC-06)."""

from uuid import uuid4

import pytest

from moveeasy.application.assistant.read_tools.boxes import (
    GetBoxContents,
    ListBoxes,
    ListFragileItems,
    packing_notes,
)
from moveeasy.application.assistant.read_tools.plan import box_label
from moveeasy.application.assistant.read_tools.support import ToolLimits, invalid_args, not_found
from moveeasy.application.assistant.tools import ToolContext, ToolSuccess
from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.application.inventory import InventoryLimits
from moveeasy.domain.enums import ContentLevel, RoomType
from moveeasy.infrastructure.packing_rules import JsonPackingRulesRepository
from tests.unit.application.test_inventory import ALICE, BOB, World, add_cmd

pytestmark = pytest.mark.anyio
RULES = JsonPackingRulesRepository()
LIMITS = ToolLimits(max_items=50, max_result_chars=6000)


@pytest.fixture
def anyio_backend():
    return "asyncio"


class Env:
    def __init__(self, limits: ToolLimits = LIMITS) -> None:
        self.w = World(limits=InventoryLimits(5, 30, 300))
        self.plan = BuildPackingPlan(
            self.w.moves, self.w.rooms, self.w.items, self.w.catalog, RULES, max_boxes=5000
        )
        w = self.w
        self.list_boxes = ListBoxes(w.moves, w.rooms, self.plan, limits)
        self.contents = GetBoxContents(w.moves, w.rooms, self.plan, limits)
        self.fragile = ListFragileItems(w.moves, w.rooms, w.items, self.plan, limits)

    async def add(self, room, key, qty=1, **kw):
        return await self.w.add_item().execute(add_cmd(room, key, qty, **kw))

    async def home(self, owner=ALICE):
        """Mudanza con salón (libros, vajilla frágil, tele frágil) y cocina (copas frágiles)."""
        move, salon = await self.w.setup(owner)
        kitchen = await self.w.create_room().execute(owner, move.id, "Cocina", RoomType.COCINA)
        await self.add(salon, "libro", 120, owner=owner)
        await self.add(salon, "vajilla_juego", 2, owner=owner)
        await self.add(salon, "televisor", 1, owner=owner)
        await self.add(kitchen, "vaso_copa", 12, owner=owner)
        return move, salon, kitchen


def ctx(user=ALICE, default=None) -> ToolContext:
    return ToolContext(user, "req-test", default_move_id=default)


# --- list_boxes ----------------------------------------------------------------------------------


async def test_list_boxes_matches_the_packing_plan_use_case_exactly():
    """AC-02/RT-01: nada se recalcula; las cajas son las de `BuildPackingPlan`."""
    env = Env()
    move, salon, kitchen = await env.home()
    result = await env.list_boxes.execute(ctx(), {})
    assert isinstance(result, ToolSuccess) and not result.truncated
    expected = (await env.plan.execute(ALICE, move.id)).plan
    plan_boxes = {b.id: b for room in expected.rooms for b in room.boxes}
    assert result.total == len(plan_boxes) > 2
    assert {b["box_id"] for b in result.data["boxes"]} == set(plan_boxes)
    for row in result.data["boxes"]:
        box = plan_boxes[row["box_id"]]
        assert row["label"] == box_label(box) and row["size"] == box.size.value
        assert row["item_count"] == len(box.lines) and row["has_fragile"] is box.fragile
    assert result.data["move_name"] == "Mudanza" and result.data["content_level"] == "normal"
    assert {b["room_name"] for b in result.data["boxes"]} == {"Salón", "Cocina"}


async def test_list_boxes_is_deterministic_and_sorted_by_room_size_and_number():
    env = Env()
    await env.home()
    first = (await env.list_boxes.execute(ctx(), {})).data["boxes"]
    second = (await env.list_boxes.execute(ctx(), {})).data["boxes"]
    assert first == second
    rooms = [b["room_name"] for b in first]
    assert rooms == sorted(rooms, key=str.casefold)


async def test_list_boxes_labels_follow_the_screen_format():
    env = Env()
    await env.home()
    labels = {b["label"] for b in (await env.list_boxes.execute(ctx(), {})).data["boxes"]}
    assert all(label.split(" n.º ")[0] in {"Pequeña", "Mediana", "Grande"} for label in labels)
    assert any(label.endswith("n.º 1") for label in labels)


async def test_list_boxes_can_be_filtered_by_room():
    env = Env()
    _, salon, kitchen = await env.home()
    result = await env.list_boxes.execute(ctx(), {"room_id": str(kitchen.id)})
    assert {b["room_name"] for b in result.data["boxes"]} == {"Cocina"}
    assert all(b["box_id"].startswith(str(kitchen.id)) for b in result.data["boxes"])


async def test_list_boxes_content_level_changes_the_plan_and_is_reported():
    env = Env()
    move, *_ = await env.home()
    normal = await env.list_boxes.execute(ctx(), {})
    big = await env.list_boxes.execute(ctx(), {"content_level": "abundante"})
    assert big.data["content_level"] == "abundante" and normal.data["content_level"] == "normal"
    expected = (await env.plan.execute(ALICE, move.id, content_level=ContentLevel.ABUNDANTE)).plan
    assert big.total == sum(len(r.boxes) for r in expected.rooms)


async def test_list_boxes_reports_rooms_without_objects():
    env = Env()
    move, *_ = await env.home()
    await env.w.create_room().execute(ALICE, move.id, "Trastero", RoomType.TRASTERO)
    result = await env.list_boxes.execute(ctx(), {})
    assert result.data["rooms_without_objects"] == ["Trastero"]


async def test_list_boxes_without_data_is_empty_not_an_error():
    env = Env()
    result = await env.list_boxes.execute(ctx(), {})
    assert isinstance(result, ToolSuccess) and result.data["boxes"] == [] and result.total == 0
    move, _ = await env.w.setup()  # mudanza con una habitación sin objetos
    result = await env.list_boxes.execute(ctx(), {})
    assert result.data["boxes"] == [] and result.data["rooms_without_objects"] == ["Salón"]


async def test_list_boxes_foreign_and_unknown_ids_are_the_same_not_found():
    env = Env()
    await env.home(ALICE)
    _, bob_room, _ = await env.home(BOB)
    assert await env.list_boxes.execute(ctx(ALICE), {"room_id": str(bob_room.id)}) is not_found
    assert await env.list_boxes.execute(ctx(ALICE), {"room_id": str(uuid4())}) is not_found
    assert await env.list_boxes.execute(ctx(ALICE), {"move_id": str(uuid4())}) is not_found


async def test_list_boxes_room_and_move_must_belong_together():
    env = Env()
    move, salon, _ = await env.home()
    other = await env.w.create_move().execute(ALICE, "Otra", None)
    assert (
        await env.list_boxes.execute(ctx(), {"room_id": str(salon.id), "move_id": str(other.id)})
        is not_found
    )
    ok = await env.list_boxes.execute(ctx(), {"room_id": str(salon.id), "move_id": str(move.id)})
    assert isinstance(ok, ToolSuccess)


@pytest.mark.parametrize(
    "args",
    [
        {"room_id": "x"},
        {"move_id": "x"},
        {"content_level": "enorme"},
        {"include_small": True},
        {"user_id": str(ALICE)},
        {"box_id": "x"},
    ],
)
async def test_list_boxes_rejects_malformed_and_unknown_arguments(args):
    assert await Env().list_boxes.execute(ctx(), args) is invalid_args


async def test_list_boxes_truncates_by_count_and_reports_the_total():
    env = Env(ToolLimits(max_items=3, max_result_chars=6000))
    await env.home()
    result = await env.list_boxes.execute(ctx(), {})
    assert result.truncated and result.total > 3 and len(result.data["boxes"]) == 3


# --- get_box_contents ----------------------------------------------------------------------------


async def first_box(env: Env, room=None, level="normal", fragile=None):
    args = {"content_level": level}
    if room is not None:
        args["room_id"] = str(room.id)
    boxes = (await env.list_boxes.execute(ctx(), args)).data["boxes"]
    return next(b for b in boxes if fragile is None or b["has_fragile"] is fragile)


async def test_get_box_contents_returns_items_fill_and_deterministic_notes():
    env = Env()
    move, salon, _ = await env.home()
    row = await first_box(env, salon, fragile=False)
    result = await env.contents.execute(ctx(), {"box_id": row["box_id"]})
    assert isinstance(result, ToolSuccess)
    box = result.data["box"]
    plan_box = next(
        b
        for r in (await env.plan.execute(ALICE, move.id)).plan.rooms
        for b in r.boxes
        if b.id == row["box_id"]
    )
    assert box["box_id"] == row["box_id"] and box["label"] == row["label"] == box_label(plan_box)
    assert box["fill_percent"] == str(plan_box.fill_percent) and box["room_name"] == "Salón"
    assert sum(i["quantity"] for i in result.data["items"] if not i["is_estimated"]) == sum(
        line.quantity for line in plan_box.lines if not line.estimated
    )
    assert result.data["packing_notes"] == packing_notes(plan_box)
    assert result.data["move_name"] == "Mudanza" and result.data["content_level"] == "normal"


async def test_get_box_contents_of_a_fragile_box_says_so_and_lists_fragile_items():
    env = Env()
    _, salon, _ = await env.home()
    row = await first_box(env, salon, fragile=True)
    result = await env.contents.execute(ctx(), {"box_id": row["box_id"]})
    assert any("Caja delicada" in note for note in result.data["packing_notes"])
    assert all(i["is_fragile"] for i in result.data["items"] if not i["is_estimated"])


async def test_packing_notes_cover_fill_provisional_and_estimated_content():
    env = Env()
    move, salon, _ = await env.home()
    plan = (await env.plan.execute(ALICE, move.id)).plan
    notes = [n for r in plan.rooms for b in r.boxes for n in packing_notes(b)]
    assert any(n.startswith("Llenado: ") and " % de la capacidad útil" in n for n in notes)
    assert any("inventariado" in n or "estimado" in n for n in notes)
    assert packing_notes(plan.rooms[0].boxes[0]) == packing_notes(plan.rooms[0].boxes[0])


async def test_get_box_contents_unknown_foreign_and_stale_ids_are_the_same_not_found():
    env = Env()
    move, salon, _ = await env.home(ALICE)
    _, bob_room, _ = await env.home(BOB)
    bob_box = (await env.list_boxes.execute(ctx(BOB), {"room_id": str(bob_room.id)})).data["boxes"][
        0
    ]
    foreign = await env.contents.execute(ctx(ALICE), {"box_id": bob_box["box_id"]})
    stale = await env.contents.execute(ctx(ALICE), {"box_id": f"{salon.id}-grande-99"})
    unknown_room = await env.contents.execute(ctx(ALICE), {"box_id": f"{uuid4()}-pequena-1"})
    assert foreign is stale is unknown_room is not_found
    assert "BOB" not in repr(foreign)


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"box_id": "no-es-una-caja"},
        {"box_id": str(uuid4())},
        {"box_id": f"{uuid4()}-xl-1"},
        {"box_id": f"{uuid4()}-pequena-1 OR 1=1"},
        {"box_id": f"{uuid4()}-pequena-1", "extra": 1},
        {"box_id": f"{uuid4()}-pequena-1", "content_level": "x"},
        {"box_id": 5},
    ],
)
async def test_get_box_contents_rejects_malformed_and_unknown_arguments(args):
    assert await Env().contents.execute(ctx(), args) is invalid_args


async def test_get_box_contents_with_the_wrong_move_is_not_found():
    env = Env()
    move, salon, _ = await env.home()
    other = await env.w.create_move().execute(ALICE, "Otra", None)
    row = await first_box(env, salon)
    args = {"box_id": row["box_id"], "move_id": str(other.id)}
    assert await env.contents.execute(ctx(), args) is not_found
    args["move_id"] = str(move.id)
    assert isinstance(await env.contents.execute(ctx(), args), ToolSuccess)


async def test_get_box_contents_uses_the_requested_content_level():
    env = Env()
    _, salon, _ = await env.home()
    big_ids = {
        b["box_id"]
        for b in (await env.list_boxes.execute(ctx(), {"content_level": "abundante"})).data["boxes"]
    }
    row = await first_box(env, salon, level="abundante")
    result = await env.contents.execute(
        ctx(), {"box_id": row["box_id"], "content_level": "abundante"}
    )
    assert isinstance(result, ToolSuccess) and result.data["content_level"] == "abundante"
    assert row["box_id"] in big_ids


async def test_get_box_contents_cleans_names_and_limits_the_item_list():
    env = Env(ToolLimits(max_items=2, max_result_chars=6000))
    _, salon, _ = await env.home()
    await env.add(salon, "libro", 5, name="Libro‮ raro​")
    row = await first_box(env, salon, fragile=False)
    result = await env.contents.execute(ctx(), {"box_id": row["box_id"]})
    assert len(result.data["items"]) <= 2
    assert all("‮" not in i["name"] and "​" not in i["name"] for i in result.data["items"])


# --- list_fragile_items --------------------------------------------------------------------------


async def test_list_fragile_items_shows_room_and_assigned_box():
    env = Env()
    move, salon, kitchen = await env.home()
    result = await env.fragile.execute(ctx(), {})
    assert isinstance(result, ToolSuccess) and result.total == len(result.data["items"])
    by_name = {i["name"]: i for i in result.data["items"]}
    assert set(by_name) == {"Juego de vajilla (12 servicios)", "Televisor", "Vaso o copa"}
    assert by_name["Vaso o copa"]["room_name"] == "Cocina" and by_name["Vaso o copa"]["box_label"]
    assert by_name["Juego de vajilla (12 servicios)"]["room_name"] == "Salón"
    assert {i["room_name"] for i in result.data["items"]} <= {"Salón", "Cocina"}
    boxes = {b["label"] for b in (await env.list_boxes.execute(ctx(), {})).data["boxes"]}
    for item in result.data["items"]:
        if item["box_label"] is not None:
            assert set(item["box_label"].split(", ")) <= boxes


async def test_a_fragile_object_that_goes_in_no_box_has_no_box_label():
    env = Env()
    _, salon, _ = await env.home()
    result = await env.fragile.execute(ctx(), {})
    tele = next(i for i in result.data["items"] if i["name"] == "Televisor")
    assert tele["box_label"] is None and tele["room_name"] == "Salón"


async def test_list_fragile_items_can_be_filtered_by_room_and_is_sorted():
    env = Env()
    _, salon, kitchen = await env.home()
    only = await env.fragile.execute(ctx(), {"room_id": str(kitchen.id)})
    assert {i["room_name"] for i in only.data["items"]} == {"Cocina"}
    everything = (await env.fragile.execute(ctx(), {})).data["items"]
    keys = [(i["room_name"].casefold(), i["name"].casefold()) for i in everything]
    assert keys == sorted(keys)


async def test_list_fragile_items_for_users_without_fragile_things_or_data_is_empty():
    env = Env()
    assert (await env.fragile.execute(ctx(), {})).data["items"] == []
    move, salon = await env.w.setup()
    await env.add(salon, "libro", 10)
    result = await env.fragile.execute(ctx(), {})
    assert result.data["items"] == [] and result.total == 0


async def test_list_fragile_items_never_leaks_other_users_items():
    env = Env()
    await env.home(ALICE)
    _, bob_salon, _ = await env.home(BOB)
    assert await env.fragile.execute(ctx(ALICE), {"room_id": str(bob_salon.id)}) is not_found
    assert await env.fragile.execute(ctx(ALICE), {"room_id": str(uuid4())}) is not_found
    mine = await env.fragile.execute(ctx(ALICE), {})
    theirs = await env.fragile.execute(ctx(BOB), {})
    assert mine.total == theirs.total  # cada uno ve solo lo suyo (mismo inventario de ejemplo)


async def test_list_fragile_items_rejects_unknown_arguments():
    assert await Env().fragile.execute(ctx(), {"user_id": str(ALICE)}) is invalid_args
    assert await Env().fragile.execute(ctx(), {"room_id": "x"}) is invalid_args


async def test_the_tool_specs_are_closed_and_never_declare_the_user():
    env = Env()
    for tool in (env.list_boxes, env.contents, env.fragile):
        schema = tool.spec.input_schema
        assert schema["additionalProperties"] is False and "user_id" not in schema["properties"]
        assert "content_level" in schema["properties"]
    assert env.contents.spec.input_schema["required"] == ["box_id"]
    assert [t.spec.name for t in (env.list_boxes, env.contents, env.fragile)] == [
        "list_boxes",
        "get_box_contents",
        "list_fragile_items",
    ]
