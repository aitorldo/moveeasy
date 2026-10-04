"""Spec 06 §14: propiedades del reparto en cajas (hypothesis) y caso peor con tiempo máximo."""

import random
import time
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from moveeasy.domain.box_allocation import (
    BOX_ORDER,
    BoxableItem,
    FluidLine,
    RoomAllocationInput,
    allocate_room,
    allocate_rooms,
    usable_capacities,
)
from moveeasy.domain.constants import DEFAULT_MAX_PLAN_BOXES
from moveeasy.domain.enums import BoxSize
from moveeasy.domain.exceptions import PlanTooLargeError

P, M, G = BoxSize.PEQUENA, BoxSize.MEDIANA, BoxSize.GRANDE
CAPS = usable_capacities(
    {P: Decimal("0.036"), M: Decimal("0.061"), G: Decimal("0.096")}, Decimal("0.85")
)
LARGEST = CAPS[G]
settings_ = settings(max_examples=120, deadline=None)

volumes = st.decimals(min_value=Decimal("0.0005"), max_value=Decimal("0.12"), places=4)
sizes = st.sampled_from(list(BoxSize))


@st.composite
def items_strategy(draw, max_items=12):
    count = draw(st.integers(0, max_items))
    out = []
    for n in range(count):
        out.append(
            BoxableItem(
                item_id=f"i{n}",
                catalog_key=draw(st.sampled_from([None, "libro", "taza"])),
                name=draw(st.text(min_size=1, max_size=6)),
                quantity=draw(st.integers(1, 1000)),
                unit_volume=draw(volumes),
                fragile=draw(st.booleans()),
                desired_box=draw(sizes),
                provisional=draw(st.booleans()),
            )
        )
    return out


@st.composite
def fluids_strategy(draw):
    return [
        FluidLine(
            label=f"f{n}",
            volume=draw(st.decimals(min_value=0, max_value=Decimal("2"), places=3)),
            box=draw(sizes),
            fragile=draw(st.booleans()),
            kind=None,
        )
        for n in range(draw(st.integers(0, 4)))
    ]


def build(items, fluid=(), key="r"):
    return RoomAllocationInput(room_key=key, items=tuple(items), fluid=tuple(fluid))


@settings_
@given(items=items_strategy(), fluid=fluids_strategy())
def test_packing_no_box_exceeds_usable_capacity(items, fluid):
    for box in allocate_room(build(items, fluid), CAPS).boxes:
        assert Decimal(0) < box.used_volume <= CAPS[box.size]
        assert box.capacity == CAPS[box.size]
        assert sum(line.volume for line in box.lines) == box.used_volume


@settings_
@given(items=items_strategy(), fluid=fluids_strategy())
def test_packing_never_mixes_fragile_with_non_fragile(items, fluid):
    fragile = {i.item_id: i.fragile for i in items}
    for box in allocate_room(build(items, fluid), CAPS).boxes:
        for line in box.lines:
            if line.item_id is not None:
                assert fragile[line.item_id] is box.fragile
            else:  # línea estimada: hereda la fragilidad de la suya
                assert any(f.label == line.label and f.fragile is box.fragile for f in fluid)


@settings_
@given(first=items_strategy(), second=items_strategy(), fluid=fluids_strategy())
def test_packing_never_mixes_rooms(first, second, fluid):
    result = allocate_rooms([build(first, fluid, "a"), build(second, (), "b")], CAPS)
    assert [r.room_key for r in result] == ["a", "b"]
    for alloc in result:
        assert all(b.room_key == alloc.room_key and b.id.startswith(alloc.room_key + "-")
                   for b in alloc.boxes)  # fmt: skip
        ids = [b.id for b in alloc.boxes]
        assert len(ids) == len(set(ids))


@settings_
@given(items=items_strategy(), fluid=fluids_strategy())
def test_every_unit_is_either_in_a_box_or_listed_outside(items, fluid):
    alloc = allocate_room(build(items, fluid), CAPS)
    placed: dict[str, int] = {}
    for box in alloc.boxes:
        for line in box.lines:
            if line.item_id is not None:
                placed[line.item_id] = placed.get(line.item_id, 0) + line.quantity
    for outside in alloc.outside:
        placed[outside.item_id] = placed.get(outside.item_id, 0) + outside.quantity
    assert placed == {i.item_id: i.quantity for i in items}
    estimated = sum(line.volume for b in alloc.boxes for line in b.lines if line.estimated)
    assert estimated == sum(f.volume for f in fluid)


@settings_
@given(items=items_strategy(), fluid=fluids_strategy())
def test_outside_items_are_exactly_those_larger_than_the_largest_usable_box(items, fluid):
    alloc = allocate_room(build(items, fluid), CAPS)
    outside = {o.item_id for o in alloc.outside}
    assert outside == {i.item_id for i in items if i.unit_volume > LARGEST}


@settings_
@given(items=items_strategy(), fluid=fluids_strategy(), seed=st.integers(0, 10_000))
def test_packing_allocator_is_deterministic(items, fluid, seed):
    """Mismo inventario, mismo plan: también si cambia el orden en que llegan los objetos."""
    baseline = allocate_room(build(items, fluid), CAPS)
    assert allocate_room(build(items, fluid), CAPS) == baseline
    shuffled = list(items)
    random.Random(seed).shuffle(shuffled)  # noqa: S311
    assert allocate_room(build(shuffled, fluid), CAPS) == baseline


@settings_
@given(items=items_strategy(), fluid=fluids_strategy())
def test_boxes_per_group_never_fall_below_the_volume_lower_bound(items, fluid):
    alloc = allocate_room(build(items, fluid), CAPS)
    for size in BoxSize:
        for fragile in (False, True):
            volume = sum(b.used_volume for b in alloc.boxes if b.size is size
                         and b.fragile is fragile)  # fmt: skip
            boxes = sum(1 for b in alloc.boxes if b.size is size and b.fragile is fragile)
            assert boxes * CAPS[size] >= volume


@settings_
@given(volume=st.decimals(min_value=0, max_value=Decimal("30"), places=3), size=sizes)
def test_fluid_only_equals_the_spec_02_ceiling_formula(volume, size):
    alloc = allocate_room(build([], [FluidLine("x", volume, size, False, None)]), CAPS)
    whole, rest = divmod(volume, CAPS[size])
    assert len(alloc.boxes) == int(whole) + (1 if rest else 0)  # ⌈volumen / capacidad⌉


@settings_
@given(
    unit=st.decimals(min_value=Decimal("0.0005"), max_value=Decimal("0.02"), places=4),
    quantity=st.integers(1, 1000),
    size=sizes,
)
def test_identical_units_match_the_closed_form(unit, quantity, size):
    """⌈unidades / ⌊capacidad / unidad⌋⌉ cajas, sin expandir las unidades una a una."""
    item = BoxableItem("x", None, "x", quantity, unit, False, size)
    alloc = allocate_room(build([item]), CAPS)
    if unit > LARGEST:
        assert alloc.boxes == ()
        return
    fitted = next(s for s in BOX_ORDER[BOX_ORDER.index(size) :] if CAPS[s] >= unit)
    per_box = int(CAPS[fitted] // unit)
    assert len(alloc.boxes) == -(-quantity // per_box)
    assert all(len(b.lines) == 1 for b in alloc.boxes)


def _worst_case_rooms(quantity_max, volume_max):
    rng = random.Random(7)  # noqa: S311 - datos de prueba reproducibles
    return [
        RoomAllocationInput(
            f"h{r}",
            tuple(
                BoxableItem(
                    item_id=f"r{r}i{n}",
                    catalog_key=None,
                    name=f"objeto {n}",
                    quantity=rng.randint(1, quantity_max),
                    unit_volume=Decimal(rng.randint(5, volume_max)) / Decimal(10_000),
                    fragile=rng.random() < 0.3,
                    desired_box=rng.choice(list(BoxSize)),
                )
                for n in range(300)
            ),
            (),
        )
        for r in range(30)
    ]


def test_worst_case_30_rooms_x_300_items_runs_within_the_time_limit():
    """30 habitaciones × 300 objetos distintos (el máximo permitido): tiempo acotado."""
    rooms = _worst_case_rooms(quantity_max=3, volume_max=100)  # 0,0005 - 0,01 m³ por unidad
    started = time.perf_counter()
    result = allocate_rooms(rooms, CAPS, max_boxes=DEFAULT_MAX_PLAN_BOXES)
    elapsed = time.perf_counter() - started
    assert elapsed < 3.0, f"el reparto tardó {elapsed:.1f} s"
    assert len(result) == 30 and all(a.boxes for a in result)
    assert sum(len(a.boxes) for a in result) <= DEFAULT_MAX_PLAN_BOXES


def test_absurd_input_is_rejected_quickly_instead_of_exploding_into_boxes():
    """300 objetos × hasta 1000 unidades por habitación darían decenas de miles de cajas."""
    rooms = _worst_case_rooms(quantity_max=1000, volume_max=600)
    started = time.perf_counter()
    with pytest.raises(PlanTooLargeError):
        allocate_rooms(rooms, CAPS, max_boxes=DEFAULT_MAX_PLAN_BOXES)
    assert time.perf_counter() - started < 3.0


def test_the_box_limit_covers_the_whole_plan_not_each_room():
    rooms = [
        RoomAllocationInput(
            f"h{n}", (BoxableItem("a", None, "a", 1, Decimal("0.01"), False, M),), ()
        )
        for n in range(4)
    ]
    assert len(allocate_rooms(rooms, CAPS, max_boxes=4)) == 4
    with pytest.raises(PlanTooLargeError):
        allocate_rooms(rooms, CAPS, max_boxes=3)
