"""Invariantes de las entidades de resultado RoomPacking y PackingPlan (spec 02 §4.3)."""

import pytest

from moveeasy.domain.enums import BoxSize, ContentLevel, PackingWarning, RoomType
from moveeasy.domain.packing import PackingPlan, RoomPacking
from moveeasy.domain.value_objects import Volume

from .conftest import D

ZERO = Volume(D("0"))
SIZES = {BoxSize.PEQUENA: 0, BoxSize.MEDIANA: 2, BoxSize.GRANDE: 1}


def packing(boxes=None, fragile=0):
    return RoomPacking("Salón", RoomType.SALON, boxes or dict(SIZES), fragile, ZERO, ZERO)


def plan(**overrides):
    fields = {
        "rooms": [packing()],
        "boxes_to_buy": dict(SIZES),
        "fragile_boxes": 0,
        "materials": [],
        "furniture_volume": ZERO,
        "boxed_volume": ZERO,
        "total_volume": ZERO,
        "content_level": ContentLevel.NORMAL,
        "rules_version": "1.0.0",
        "catalog_version": "1.0.0",
        "warnings": {PackingWarning.EMPTY_PLAN},
    }
    fields.update(overrides)
    return PackingPlan(**fields)


def test_room_packing_valid():
    assert packing(fragile=3).fragile_boxes == 3


@pytest.mark.parametrize(
    "boxes",
    [
        {BoxSize.MEDIANA: 1},  # faltan tamaños
        {**SIZES, BoxSize.GRANDE: -1},  # negativo
    ],
)
def test_room_packing_boxes_must_have_three_sizes_non_negative(boxes):
    with pytest.raises(ValueError):
        packing(boxes)


@pytest.mark.parametrize("fragile", [-1, 4])
def test_room_packing_fragile_boxes_within_total(fragile):
    with pytest.raises(ValueError):
        packing(fragile=fragile)


def test_room_packing_boxes_are_read_only_and_detached():
    source = dict(SIZES)
    p = packing(source)
    source[BoxSize.GRANDE] = 99
    assert p.boxes[BoxSize.GRANDE] == 1
    with pytest.raises(TypeError):
        p.boxes[BoxSize.GRANDE] = 5


def test_plan_normalizes_collections_to_immutable_types():
    p = plan()
    assert isinstance(p.rooms, tuple) and isinstance(p.materials, tuple)
    assert isinstance(p.warnings, frozenset)
    with pytest.raises(TypeError):
        p.boxes_to_buy[BoxSize.GRANDE] = 0


def test_plan_boxes_to_buy_must_have_three_sizes():
    with pytest.raises(ValueError):
        plan(boxes_to_buy={BoxSize.MEDIANA: 1})
