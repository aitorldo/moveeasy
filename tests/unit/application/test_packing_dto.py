from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from moveeasy.application.dto import (
    EstimatePackingCommand,
    ItemInput,
    PackingPlanResult,
    RoomInput,
)
from moveeasy.domain.enums import BoxSize, ContentLevel, PackingWarning, RoomType
from moveeasy.domain.services import PackingCalculator
from tests.unit.domain.conftest import build_rules, inv, room

D = Decimal


def plan_of(*items, level=ContentLevel.NORMAL):
    return PackingCalculator().calculate(
        [room(RoomType.DORMITORIO, *items, label="Dormitorio")], level, build_rules(), "1.0.0"
    )


def test_item_input_estimated_volume_defaults_to_none():
    assert ItemInput("silla", 1).estimated_volume_m3 is None


def test_inputs_are_frozen():
    command = EstimatePackingCommand(
        ContentLevel.NORMAL,
        (RoomInput("A", RoomType.SALON, (ItemInput("silla", 1, D("0.5")),)),),
    )
    with pytest.raises(FrozenInstanceError):
        command.content_level = ContentLevel.ABUNDANTE
    with pytest.raises(FrozenInstanceError):
        command.rooms[0].items[0].quantity = 2


def test_rn12_result_volumes_are_rounded_half_up_to_two_decimals():
    plan = plan_of(inv("armario_2_puertas"), inv("mesita_noche", 2), inv("cama_doble"))
    assert plan.total_volume.value == D("4.402")  # precisión completa en el dominio
    result = PackingPlanResult.from_plan(plan)
    assert result.total_volume == D("4.40")
    assert result.boxed_volume == D("0.60")
    assert result.furniture_volume == D("3.80")
    assert all(isinstance(v, Decimal) for v in (result.total_volume, result.boxed_volume))


def test_rn12_half_up_not_bankers_rounding():
    plan = PackingCalculator().calculate(
        [room(RoomType.SALON, inv("silla"), label="A")],
        ContentLevel.NORMAL,
        build_rules(),
        "1.0.0",
    )
    object.__setattr__(plan, "furniture_volume", plan.furniture_volume.__class__(D("0.005")))
    assert PackingPlanResult.from_plan(plan).furniture_volume == D("0.01")


def test_result_reuses_domain_entities_and_carries_versions():
    plan = plan_of(inv("armario_2_puertas"))
    result = PackingPlanResult.from_plan(plan)
    assert result.rooms == plan.rooms
    assert result.materials == plan.materials
    assert result.boxes_to_buy == plan.boxes_to_buy
    assert result.fragile_boxes == plan.fragile_boxes
    assert result.content_level is ContentLevel.NORMAL
    assert (result.rules_version, result.catalog_version) == ("1.0.0", "1.0.0")
    assert result.warnings == plan.warnings


def test_result_is_immutable():
    result = PackingPlanResult.from_plan(plan_of(inv("armario_2_puertas")))
    with pytest.raises(FrozenInstanceError):
        result.total_volume = D("0")
    with pytest.raises(TypeError):
        result.boxes_to_buy[BoxSize.GRANDE] = 0
    assert isinstance(result.rooms, tuple)
    assert isinstance(result.materials, tuple)
    assert isinstance(result.warnings, frozenset)
    assert all(isinstance(w, PackingWarning) for w in result.warnings)
