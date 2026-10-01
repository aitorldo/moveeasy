"""Propiedades (hypothesis) de §12: monotonía, cotas y coherencia de volúmenes."""

from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from moveeasy.domain.enums import BoxSize, ContentKind, ContentLevel, RoomType
from moveeasy.domain.services import PackingCalculator

from .conftest import build_rules, custom_item, room, rule, rules_with_base

volumes = st.decimals(min_value=0, max_value=60, places=3)
levels = st.sampled_from(list(ContentLevel))
kinds = st.sampled_from(list(ContentKind))
settings_ = settings(max_examples=150, deadline=None)


def plan_for(volume, kind=ContentKind.VARIOS, level=ContentLevel.NORMAL, rules=None, count=1):
    base = rules or rules_with_base({RoomType.SALON: (rule(kind, volume),)})
    rooms = [room(label=f"H{i}") for i in range(count)]
    return PackingCalculator().calculate(rooms, level, base, "1.0.0")


@settings_
@given(a=volumes, b=volumes, kind=kinds, level=levels)
def test_more_content_never_gives_fewer_boxes(a, b, kind, level):
    low, high = sorted((a, b))
    assert sum(plan_for(low, kind, level).rooms[0].boxes.values()) <= sum(
        plan_for(high, kind, level).rooms[0].boxes.values()
    )


@settings_
@given(volume=volumes, kind=kinds, count=st.integers(1, 30))
def test_boxes_to_buy_never_less_than_the_sum_of_room_boxes(volume, kind, count):
    plan = plan_for(volume, kind, count=count)
    for size in BoxSize:
        assert plan.boxes_to_buy[size] >= sum(r.boxes[size] for r in plan.rooms)


@settings_
@given(volume=volumes, kind=kinds, level=levels)
def test_total_volume_is_furniture_plus_boxed(volume, kind, level):
    plan = plan_for(volume, kind, level)
    assert plan.total_volume.value == plan.furniture_volume.value + plan.boxed_volume.value


@settings_
@given(volume=volumes, kind=kinds)
def test_boxes_are_the_minimum_that_hold_the_content(volume, kind):
    rules = build_rules(
        room_base_contents={r: () for r in RoomType} | {RoomType.SALON: (rule(kind, volume),)}
    )
    plan = plan_for(volume, rules=rules)
    kp = rules.kind_packing[kind]
    capacity = rules.boxes[kp.box_size].volume_m3 * rules.fill_factor
    n = plan.rooms[0].boxes[kp.box_size]
    assert n * capacity >= volume
    assert n == 0 or (n - 1) * capacity < volume


@settings_
@given(volume=volumes, kind=kinds, level=levels)
def test_fragile_boxes_never_exceed_total_boxes_and_calculation_is_deterministic(
    volume, kind, level
):
    first, second = plan_for(volume, kind, level), plan_for(volume, kind, level)
    assert first == second
    assert first.fragile_boxes <= sum(first.rooms[0].boxes.values())


@settings_
@given(quantity=st.integers(1, 50), volume=st.decimals(min_value="0.01", max_value="3", places=2))
def test_materials_are_positive_and_in_enum_order(quantity, volume):
    item = custom_item(volume=volume, quantity=quantity)
    plan = PackingCalculator().calculate(
        [room(RoomType.SALON, item)], ContentLevel.NORMAL, build_rules(), "1.0.0"
    )
    assert all(m.quantity > 0 for m in plan.materials)
    order = [m.material for m in plan.materials]
    assert order == sorted(order, key=list(type(order[0])).index) if order else True
    assert Decimal(plan.furniture_volume.value) == volume * quantity
