"""Spec 08 §5, §9 y CA-1..CA-9: caso de uso GenerateBoxLabels con repositorios y renderer falsos."""

import logging
import time
from collections.abc import Sequence
from uuid import uuid4

import pytest

from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.application.errors import LabelRenderError, ResourceNotFoundError
from moveeasy.application.generate_box_labels import GenerateBoxLabels, LabelFilters
from moveeasy.application.inventory import InventoryLimits
from moveeasy.application.ports import LabelRenderer
from moveeasy.domain.enums import ContentLevel, RoomType
from moveeasy.domain.exceptions import NoBoxesMatchError, TooManyBoxesError
from moveeasy.domain.labels import BoxLabel, LabelLayout
from moveeasy.infrastructure.packing_rules import JsonPackingRulesRepository
from tests.unit.application.test_inventory import ALICE, BOB, World, add_cmd

pytestmark = pytest.mark.anyio
RULES = JsonPackingRulesRepository()
BIG = InventoryLimits(max_moves=5, max_rooms_per_move=30, max_items_per_room=300)


class FakeLabelRenderer(LabelRenderer):
    def __init__(self, pdf: bytes = b"%PDF-fake", error: Exception | None = None, delay=0.0):
        self.pdf, self.error, self.delay = pdf, error, delay
        self.calls: list[tuple[list[BoxLabel], LabelLayout]] = []

    def render(self, labels: Sequence[BoxLabel], layout: LabelLayout) -> bytes:
        self.calls.append((list(labels), layout))
        time.sleep(self.delay)
        if self.error:
            raise self.error
        return self.pdf


def make(w: World, renderer=None, *, max_boxes=200, timeout=5.0, max_bytes=1_000_000):
    renderer = renderer or FakeLabelRenderer()
    plan = BuildPackingPlan(w.moves, w.rooms, w.items, w.catalog, RULES, max_boxes=5000)
    uc = GenerateBoxLabels(
        w.moves,
        plan,
        renderer,
        max_boxes=max_boxes,
        render_timeout_s=timeout,
        max_pdf_bytes=max_bytes,
    )
    return uc, renderer


async def add(w, room, key, qty=1, owner=ALICE):
    return await w.add_item().execute(add_cmd(room, key, qty, owner=owner))


@pytest.fixture
def w() -> World:
    return World(limits=BIG)


@pytest.fixture
async def two_rooms(w):
    """Salón con 3 cajas de libros y una habitación con vasos frágiles (aparte del salón)."""
    move, salon = await w.setup()
    await add(w, salon, "libro", 150)
    cocina = await w.create_room().execute(ALICE, move.id, "Cocina", RoomType.COCINA)
    await add(w, cocina, "vaso_copa", 4)
    return move, salon, cocina


def numbers(renderer) -> list[int]:
    return [label.number for label in renderer.calls[-1][0]]


async def test_ca1_returns_renderer_bytes_with_one_label_per_box(w, two_rooms):
    move, *_ = two_rooms
    uc, renderer = make(w)
    pdf = await uc.execute(ALICE, move.id)
    labels, layout = renderer.calls[0]
    assert pdf == b"%PDF-fake" and layout is LabelLayout.SHEET_A4
    assert numbers(renderer) == list(range(1, len(labels) + 1)) and len(labels) >= 2
    assert {label.total for label in labels} == {len(labels)}


async def test_ca2_labels_carry_room_name_and_move_data(w, two_rooms):
    move, *_ = two_rooms
    uc, renderer = make(w)
    await uc.execute(ALICE, move.id)
    labels = renderer.calls[0][0]
    assert {label.room_name for label in labels} == {"Salón", "Cocina"}
    assert {label.move_name for label in labels} == {"Mudanza"}
    assert len({label.reference_code for label in labels}) == len(labels)


async def test_ca3_boxes_with_fragile_items_are_marked_fragile(w, two_rooms):
    move, *_ = two_rooms
    uc, renderer = make(w)
    await uc.execute(ALICE, move.id)
    by_room = {label.room_name: label.is_fragile for label in renderer.calls[0][0]}
    assert by_room == {"Salón": False, "Cocina": True}


async def test_ca4_layout_is_passed_to_the_renderer(w, two_rooms):
    move, *_ = two_rooms
    uc, renderer = make(w)
    await uc.execute(ALICE, move.id, layout=LabelLayout.SINGLE_A6)
    assert renderer.calls[0][1] is LabelLayout.SINGLE_A6


async def test_ca5_room_filter_prints_only_that_room_keeping_global_numbers(w, two_rooms):
    move, salon, cocina = two_rooms
    uc, renderer = make(w)
    await uc.execute(ALICE, move.id)
    all_labels = renderer.calls[0][0]
    await uc.execute(ALICE, move.id, LabelFilters(room_id=cocina.id))
    only = renderer.calls[1][0]
    assert {label.room_name for label in only} == {"Cocina"}
    expected = [lb for lb in all_labels if lb.room_name == "Cocina"]
    assert [(lb.number, lb.total) for lb in only] == [(lb.number, lb.total) for lb in expected]
    assert only[0].number > 1  # case 14: no se renumera al filtrar


async def test_ca5_box_ids_filter_and_duplicates_are_collapsed(w, two_rooms):
    move, salon, _ = two_rooms
    plan = BuildPackingPlan(w.moves, w.rooms, w.items, w.catalog, RULES, max_boxes=5000)
    view = await plan.execute(ALICE, move.id)
    wanted = view.plan.rooms[0].boxes[1].id
    uc, renderer = make(w)
    await uc.execute(ALICE, move.id, LabelFilters(box_ids=(wanted, wanted, wanted)))
    labels = renderer.calls[0][0]
    assert len(labels) == 1 and labels[0].number == 2 and labels[0].total > 2


async def test_ca5_filters_are_combined_as_intersection(w, two_rooms):
    move, salon, cocina = two_rooms
    plan = BuildPackingPlan(w.moves, w.rooms, w.items, w.catalog, RULES, max_boxes=5000)
    salon_box = (await plan.execute(ALICE, move.id)).plan.rooms[0].boxes[0].id
    uc, _ = make(w)
    with pytest.raises(NoBoxesMatchError):
        await uc.execute(ALICE, move.id, LabelFilters(room_id=cocina.id, box_ids=(salon_box,)))


async def test_ca6_foreign_move_is_not_found(w, two_rooms):
    move, *_ = two_rooms
    uc, renderer = make(w)
    with pytest.raises(ResourceNotFoundError):
        await uc.execute(BOB, move.id)
    assert renderer.calls == []


async def test_ca6_unknown_move_is_not_found(w):
    uc, _ = make(w)
    with pytest.raises(ResourceNotFoundError):
        await uc.execute(ALICE, uuid4())


async def test_ca6_foreign_or_unknown_room_is_not_found(w, two_rooms):
    move, *_ = two_rooms
    bob_move, bob_room = await w.setup(BOB)
    await add(w, bob_room, "libro", 5, owner=BOB)
    uc, renderer = make(w)
    for room_id in (bob_room.id, uuid4()):
        with pytest.raises(ResourceNotFoundError):
            await uc.execute(ALICE, move.id, LabelFilters(room_id=room_id))
    assert renderer.calls == []


async def test_case10_foreign_box_id_is_not_found_and_nothing_is_rendered(w, two_rooms):
    move, *_ = two_rooms
    bob_move, bob_room = await w.setup(BOB)
    await add(w, bob_room, "libro", 5, owner=BOB)
    bob_box = (
        (
            await BuildPackingPlan(
                w.moves, w.rooms, w.items, w.catalog, RULES, max_boxes=5000
            ).execute(BOB, bob_move.id)
        )
        .plan.rooms[0]
        .boxes[0]
        .id
    )
    uc, renderer = make(w)
    for ids in ((bob_box,), (bob_box, "no-existe-mediana-1")):
        with pytest.raises(ResourceNotFoundError):
            await uc.execute(ALICE, move.id, LabelFilters(box_ids=ids))
    assert renderer.calls == []


async def test_case1_move_without_boxes_is_no_boxes_match(w):
    move, _ = await w.setup()  # una habitación vacía: el plan no tiene cajas
    uc, renderer = make(w)
    with pytest.raises(NoBoxesMatchError):
        await uc.execute(ALICE, move.id)
    assert renderer.calls == []


async def test_case1_existing_room_without_boxes_is_no_boxes_match_not_404(w, two_rooms):
    move, *_ = two_rooms
    vacia = await w.create_room().execute(ALICE, move.id, "Vacía", RoomType.TRASTERO)
    uc, _ = make(w)
    with pytest.raises(NoBoxesMatchError):
        await uc.execute(ALICE, move.id, LabelFilters(room_id=vacia.id))


async def test_case12_more_boxes_than_the_limit_is_too_many(w, two_rooms):
    move, *_ = two_rooms
    uc, renderer = make(w, max_boxes=1)
    with pytest.raises(TooManyBoxesError):
        await uc.execute(ALICE, move.id)
    assert renderer.calls == []


async def test_case12_too_many_box_ids_is_too_many(w, two_rooms):
    move, *_ = two_rooms
    uc, _ = make(w, max_boxes=2)
    with pytest.raises(TooManyBoxesError):
        await uc.execute(ALICE, move.id, LabelFilters(box_ids=("a", "b", "c")))


async def test_case2_labels_follow_the_current_inventory_on_every_call(w, two_rooms):
    move, salon, _ = two_rooms
    uc, renderer = make(w)
    await uc.execute(ALICE, move.id)
    before = len(renderer.calls[0][0])
    await add(w, salon, "libro", 600)
    await uc.execute(ALICE, move.id)
    assert len(renderer.calls[1][0]) > before


async def test_render_failure_is_wrapped_in_a_generic_error(w, two_rooms):
    move, *_ = two_rooms
    uc, _ = make(w, FakeLabelRenderer(error=RuntimeError("detalle interno secreto")))
    with pytest.raises(LabelRenderError) as caught:
        await uc.execute(ALICE, move.id)
    assert "secreto" not in str(caught.value)


async def test_render_timeout_is_a_render_error(w, two_rooms):
    move, *_ = two_rooms
    uc, _ = make(w, FakeLabelRenderer(delay=0.5), timeout=0.05)
    with pytest.raises(LabelRenderError):
        await uc.execute(ALICE, move.id)


async def test_pdf_larger_than_the_limit_is_a_render_error(w, two_rooms):
    move, *_ = two_rooms
    uc, _ = make(w, FakeLabelRenderer(pdf=b"x" * 100), max_bytes=10)
    with pytest.raises(LabelRenderError):
        await uc.execute(ALICE, move.id)


async def test_ca9_logs_contain_metadata_only(w, two_rooms, caplog):
    move, *_ = two_rooms
    uc, _ = make(w)
    with caplog.at_level(logging.INFO, logger="moveeasy.labels"):
        await uc.execute(ALICE, move.id)
    text = caplog.text
    assert "box_labels_generated" in text and str(move.id) in text
    for secret in ("Salón", "Cocina", "Mudanza", "Libro", "Vaso"):
        assert secret not in text


async def test_ca9_failure_logs_do_not_contain_the_error_message(w, two_rooms, caplog):
    move, *_ = two_rooms
    uc, _ = make(w, FakeLabelRenderer(error=RuntimeError("contenido Salón")))
    with caplog.at_level(logging.INFO, logger="moveeasy.labels"), pytest.raises(LabelRenderError):
        await uc.execute(ALICE, move.id)
    assert "RuntimeError" in caplog.text and "Salón" not in caplog.text


async def test_content_level_is_the_one_the_user_sees_in_the_plan(w, two_rooms):
    move, *_ = two_rooms
    plan = BuildPackingPlan(w.moves, w.rooms, w.items, w.catalog, RULES, max_boxes=5000)
    uc, renderer = make(w)
    totals = {}
    for level in ContentLevel:
        view = await plan.execute(ALICE, move.id, None, level)
        await uc.execute(ALICE, move.id, content_level=level)
        totals[level] = (sum(len(r.boxes) for r in view.plan.rooms), len(renderer.calls[-1][0]))
    assert all(from_plan == labels for from_plan, labels in totals.values())
    assert totals[ContentLevel.MINIMALISTA][0] < totals[ContentLevel.ABUNDANTE][0]
