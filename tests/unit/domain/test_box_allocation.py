"""Spec 06 RN-16, RN-17, RN-18: reparto en cajas (first-fit decreasing), función pura."""

from decimal import Decimal

import pytest

from moveeasy.domain.box_allocation import (
    BoxableItem,
    FluidLine,
    OutsideReason,
    RoomAllocationInput,
    allocate_room,
    allocate_rooms,
    usable_capacities,
)
from moveeasy.domain.enums import BoxSize

P, M, G = BoxSize.PEQUENA, BoxSize.MEDIANA, BoxSize.GRANDE
# Capacidad útil de la spec 02: volumen de caja × fill_factor 0,85
CAPS = usable_capacities(
    {P: Decimal("0.036"), M: Decimal("0.061"), G: Decimal("0.096")}, Decimal("0.85")
)


def it(item_id, unit, qty=1, box=M, fragile=False, key=None, name=None, provisional=False):
    return BoxableItem(
        item_id=item_id,
        catalog_key=key,
        name=name or item_id,
        quantity=qty,
        unit_volume=Decimal(str(unit)),
        fragile=fragile,
        desired_box=box,
        provisional=provisional,
    )


def room(items=(), fluid=(), key="salon") -> RoomAllocationInput:
    return RoomAllocationInput(room_key=key, items=tuple(items), fluid=tuple(fluid))


def count(alloc, size=None, fragile=None) -> int:
    return sum(
        1
        for b in alloc.boxes
        if (size is None or b.size is size) and (fragile is None or b.fragile is fragile)
    )


def test_usable_capacities_apply_the_spec_02_fill_factor():
    assert CAPS == {P: Decimal("0.03060"), M: Decimal("0.05185"), G: Decimal("0.08160")}


# --- Qué se encaja y qué queda fuera (RN-16) -----------------------------------------------------


def test_oversized_item_goes_outside_boxes():
    alloc = allocate_room(room([it("monitor", "0.09", box=G)]), CAPS)  # 0,09 > 0,0816
    assert alloc.boxes == ()
    assert [(o.item_id, o.reason, o.quantity) for o in alloc.outside] == [
        ("monitor", OutsideReason.EXCEEDS_LARGEST_BOX, 1)
    ]


def test_item_exactly_at_the_largest_capacity_still_fits():
    alloc = allocate_room(room([it("x", "0.0816", box=G)]), CAPS)
    assert count(alloc) == 1 and alloc.outside == ()


def test_item_without_volume_is_listed_outside_with_its_own_reason():
    alloc = allocate_room(room([it("raro", 0)]), CAPS)
    assert alloc.boxes == ()
    assert alloc.outside[0].reason is OutsideReason.NO_VOLUME


def test_unit_larger_than_the_preferred_box_moves_up_to_the_next_size_that_fits():
    alloc = allocate_room(room([it("impresora", "0.04", box=P)]), CAPS)  # >0,0306, ≤0,05185
    assert [b.size for b in alloc.boxes] == [M]
    alloc = allocate_room(room([it("grande", "0.06", box=P)]), CAPS)
    assert [b.size for b in alloc.boxes] == [G]


# --- First-fit decreasing -----------------------------------------------------------------------


def test_first_fit_decreasing_fills_gaps_largest_first():
    items = [it("c", "0.01"), it("a", "0.03"), it("b", "0.02")]  # capacidad 0,05185
    alloc = allocate_room(room(items), CAPS)
    assert count(alloc, M) == 2
    first = alloc.boxes[0]
    assert [line.item_id for line in first.lines] == ["a", "b"]  # 0,03 + 0,02 = 0,05
    assert [line.item_id for line in alloc.boxes[1].lines] == ["c"]


def test_identical_units_are_not_expanded_one_by_one():
    alloc = allocate_room(room([it("libro", "0.001", qty=1000, box=P)]), CAPS)
    assert count(alloc, P) == 34  # 30 libros por caja (0,0306 / 0,001) → 33 llenas + 1 con 10
    lines = [line for b in alloc.boxes for line in b.lines]
    assert len(lines) == 34  # una línea por caja, no una por unidad
    assert sorted({line.quantity for line in lines}) == [10, 30]
    assert sum(line.quantity for line in lines) == 1000


def test_remaining_units_fill_the_gaps_of_open_boxes_before_opening_new_ones():
    items = [it("grande", "0.0286", box=P), it("pequeno", "0.001", qty=5, box=P)]
    alloc = allocate_room(room(items), CAPS)  # hueco de la 1.ª caja: 0,0306 − 0,0286 = 0,002
    assert count(alloc) == 2
    in_first = {line.item_id: line.quantity for line in alloc.boxes[0].lines}
    in_second = {line.item_id: line.quantity for line in alloc.boxes[1].lines}
    assert in_first == {"grande": 1, "pequeno": 2}
    assert in_second == {"pequeno": 3}


# --- Delicados y habitaciones (RN-17) -----------------------------------------------------------


def test_fragile_and_non_fragile_never_share_a_box():
    items = [it("copas", "0.001", qty=5, fragile=True), it("platos", "0.001", qty=5)]
    alloc = allocate_room(room(items), CAPS)
    assert count(alloc, fragile=True) == 1 and count(alloc, fragile=False) == 1
    for box in alloc.boxes:
        names = {line.item_id for line in box.lines}
        assert names == ({"copas"} if box.fragile else {"platos"})


def test_a_box_with_only_fragile_content_is_marked_fragile_and_lists_them():
    alloc = allocate_room(room([it("copas", "0.001", qty=3, fragile=True)]), CAPS)
    box = alloc.boxes[0]
    assert box.fragile is True and box.fragile_item_ids == ("copas",)


def test_non_fragile_boxes_have_no_fragile_items():
    box = allocate_room(room([it("libros", "0.001", qty=3, box=P)]), CAPS).boxes[0]
    assert box.fragile is False and box.fragile_item_ids == ()


def test_rooms_are_allocated_independently_and_boxes_never_mix_rooms():
    rooms = [
        room([it("a", "0.01")], key="salon"),
        room([it("b", "0.01")], key="cocina"),
    ]
    result = allocate_rooms(rooms, CAPS)
    assert [r.room_key for r in result] == ["salon", "cocina"]
    assert [b.id for b in result[0].boxes] == ["salon-mediana-1"]
    assert [b.id for b in result[1].boxes] == ["cocina-mediana-1"]
    assert all(b.room_key == r.room_key for r in result for b in r.boxes)


def test_box_ids_are_stable_and_numbered_per_room_and_size():
    items = [
        it("a", "0.05"),  # mediana no frágil
        it("b", "0.05"),  # mediana no frágil (2.ª caja)
        it("c", "0.02", fragile=True),  # mediana frágil
        it("d", "0.02", box=P),  # pequeña
    ]
    ids = [b.id for b in allocate_room(room(items, key="h1"), CAPS).boxes]
    assert ids == ["h1-pequena-1", "h1-mediana-1", "h1-mediana-2", "h1-mediana-3"]


def test_fill_ratio_is_relative_to_the_usable_capacity():
    alloc = allocate_room(room([it("a", "0.025", box=P)]), CAPS)  # 0,025 / 0,0306
    assert alloc.boxes[0].used_volume == Decimal("0.025")
    assert alloc.boxes[0].capacity == Decimal("0.03060")
    assert alloc.boxes[0].fill_percent == Decimal("81.7")  # 0,025 / 0,0306 → 81,699 %


# --- Provisionales (RN-20) ----------------------------------------------------------------------


def test_provisional_flag_travels_to_the_box_lines():
    alloc = allocate_room(
        room([it("a", "0.01", provisional=True), it("b", "0.01", provisional=False)]), CAPS
    )
    lines = {line.item_id: line for box in alloc.boxes for line in box.lines}
    assert lines["a"].provisional is True and lines["b"].provisional is False
    assert alloc.boxes[0].has_provisional is True


# --- Líneas estimadas de la spec 02 (volumen divisible) -----------------------------------------


def fluid(volume, box=G, fragile=False, label="ropa"):
    return FluidLine(label=label, volume=Decimal(str(volume)), box=box, fragile=fragile, kind=label)


def test_fluid_only_matches_the_spec_02_formula_ceil_volume_over_capacity():
    # Ejemplo A de la spec 02: 0,40 m³ de ropa y textil en cajas grandes → 5 cajas
    alloc = allocate_room(room(fluid=[fluid("0.40")]), CAPS)
    assert count(alloc, G) == 5
    assert all(line.estimated for b in alloc.boxes for line in b.lines)


def test_fluid_exactly_filling_n_boxes_gives_n_boxes():
    alloc = allocate_room(room(fluid=[fluid("0.2448")]), CAPS)  # 3 × 0,0816
    assert count(alloc, G) == 3


def test_fluid_fills_the_gaps_left_by_real_items_before_opening_a_box():
    alloc = allocate_room(room([it("a", "0.06", box=G)], fluid=[fluid("0.03")]), CAPS)
    assert count(alloc, G) == 2
    first, second = alloc.boxes
    assert first.used_volume == Decimal("0.0816")  # 0,06 + 0,0216 de ropa estimada
    assert second.used_volume == Decimal("0.0084")
    assert [line.estimated for line in first.lines] == [False, True]


def test_fluid_with_a_different_fragility_does_not_use_those_gaps():
    alloc = allocate_room(
        room([it("a", "0.06", box=G)], fluid=[fluid("0.01", fragile=True, label="menaje")]), CAPS
    )
    assert count(alloc, G) == 2 and count(alloc, G, fragile=True) == 1


def test_zero_volume_fluid_creates_no_box():
    assert allocate_room(room(fluid=[fluid(0)]), CAPS).boxes == ()


def test_fluid_lines_report_their_label():
    alloc = allocate_room(room(fluid=[fluid("0.01", label="libros")]), CAPS)
    line = alloc.boxes[0].lines[0]
    assert (line.label, line.estimated, line.item_id) == ("libros", True, None)


# --- Validación de entrada ----------------------------------------------------------------------


def test_invalid_input_is_rejected():
    from moveeasy.domain.exceptions import InvalidInventoryError

    with pytest.raises(InvalidInventoryError):
        it("a", -1)
    with pytest.raises(InvalidInventoryError):
        it("a", "0.01", qty=0)
    with pytest.raises(InvalidInventoryError):
        fluid(-1)
    with pytest.raises(InvalidInventoryError):
        usable_capacities({P: Decimal("0.036")}, Decimal("0.85"))  # faltan tamaños
