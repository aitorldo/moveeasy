"""CA-14 y invariantes de los value objects de la spec 02 (§4.2, §4.3)."""

from dataclasses import FrozenInstanceError, replace
from decimal import Decimal

import pytest

from moveeasy.domain.enums import (
    BoxSize,
    ContentKind,
    ContentLevel,
    Material,
    MaterialUnit,
    RoomType,
)
from moveeasy.domain.exceptions import DomainError, InvalidPackingRulesError
from moveeasy.domain.packing import (
    BoxSpec,
    ContentRule,
    KindPacking,
    MaterialLine,
    MaterialRules,
    PackingRules,
)

from .conftest import D, build_rules, rule, v100_material_rules, with_material


def test_v100_rules_build(packing_rules):
    assert packing_rules.version == "1.0.0"
    assert set(packing_rules.boxes) == set(BoxSize)
    assert set(packing_rules.kind_packing) == set(ContentKind)
    assert set(packing_rules.room_base_contents) == set(RoomType)


def test_invalid_packing_rules_error_is_domain_and_value_error():
    assert issubclass(InvalidPackingRulesError, DomainError)
    assert issubclass(InvalidPackingRulesError, ValueError)


# --- CA-14: fill_factor y safety_margin --------------------------------------------------------


@pytest.mark.parametrize("fill", ["0.50", "0.85", "1.00"])
def test_ca14_fill_factor_in_range_is_accepted(fill):
    assert build_rules(fill_factor=D(fill)).fill_factor == D(fill)


@pytest.mark.parametrize("fill", ["0.49", "0.4999", "1.01", "0", "-0.5", "NaN", "Infinity"])
def test_ca14_fill_factor_out_of_range_is_rejected(fill):
    with pytest.raises(InvalidPackingRulesError):
        build_rules(fill_factor=D(fill))


@pytest.mark.parametrize("margin", ["0", "0.00", "0.10", "0.50"])
def test_ca14_safety_margin_in_range_is_accepted(margin):
    assert build_rules(safety_margin=D(margin)).safety_margin == D(margin)


@pytest.mark.parametrize("margin", ["-0.01", "0.51", "1", "NaN", "Infinity"])
def test_ca14_safety_margin_out_of_range_is_rejected(margin):
    with pytest.raises(InvalidPackingRulesError):
        build_rules(safety_margin=D(margin))


# --- CA-14: tamaños, niveles y tipos ausentes --------------------------------------------------


@pytest.mark.parametrize("missing", list(BoxSize))
def test_ca14_missing_box_size_is_rejected(packing_rules, missing):
    boxes = {s: b for s, b in packing_rules.boxes.items() if s is not missing}
    with pytest.raises(InvalidPackingRulesError):
        build_rules(boxes=boxes)


def test_ca14_box_key_must_match_its_spec_size(packing_rules):
    boxes = dict(packing_rules.boxes)
    boxes[BoxSize.PEQUENA] = BoxSpec(BoxSize.GRANDE, D("0.036"))
    with pytest.raises(InvalidPackingRulesError):
        build_rules(boxes=boxes)


@pytest.mark.parametrize("missing", list(ContentLevel))
def test_ca14_missing_level_is_rejected(packing_rules, missing):
    levels = {k: v for k, v in packing_rules.level_multipliers.items() if k is not missing}
    with pytest.raises(InvalidPackingRulesError):
        build_rules(level_multipliers=levels)


@pytest.mark.parametrize("value", ["0", "-1", "NaN", "Infinity"])
def test_ca14_level_multiplier_must_be_positive_and_finite(packing_rules, value):
    levels = dict(packing_rules.level_multipliers)
    levels[ContentLevel.NORMAL] = D(value)
    with pytest.raises(InvalidPackingRulesError):
        build_rules(level_multipliers=levels)


@pytest.mark.parametrize("missing", list(ContentKind))
def test_ca14_missing_content_kind_is_rejected(packing_rules, missing):
    kinds = {k: v for k, v in packing_rules.kind_packing.items() if k is not missing}
    with pytest.raises(InvalidPackingRulesError):
        build_rules(kind_packing=kinds)


@pytest.mark.parametrize("missing", list(RoomType))
def test_ca14_room_base_contents_must_have_every_room_type(packing_rules, missing):
    base = {k: v for k, v in packing_rules.room_base_contents.items() if k is not missing}
    with pytest.raises(InvalidPackingRulesError):
        build_rules(room_base_contents=base)


def test_ca14_room_base_contents_may_be_empty_tuples():
    rules = build_rules(room_base_contents={room: () for room in RoomType})
    assert all(contents == () for contents in rules.room_base_contents.values())


@pytest.mark.parametrize("version", ["1.0", "v1.0.0", "uno", "", "1.0.0-beta"])
def test_ca14_version_must_be_semver(version):
    with pytest.raises(InvalidPackingRulesError):
        build_rules(version=version)


@pytest.mark.parametrize("key", ["Armario", "1armario", "a", "con espacio", "x" * 51, ""])
def test_ca14_item_contents_keys_must_have_valid_format(key):
    with pytest.raises(InvalidPackingRulesError):
        build_rules(item_contents={key: (rule(ContentKind.ROPA, "0.1"),)})


def test_item_contents_may_be_empty():
    assert build_rules(item_contents={}).item_contents == {}


# --- CA-14: material_rules ---------------------------------------------------------------------

_MATERIAL_FIELDS = [f for f in MaterialRules.__dataclass_fields__]


@pytest.mark.parametrize("field", _MATERIAL_FIELDS)
@pytest.mark.parametrize("value", ["0", "-1", "NaN", "Infinity"])
def test_ca14_every_material_coefficient_must_be_positive_and_finite(field, value):
    with pytest.raises(InvalidPackingRulesError):
        with_material(**{field: D(value)})


def test_material_rules_has_the_nine_coefficients_of_5_4():
    assert len(_MATERIAL_FIELDS) == 9


# --- Value objects -----------------------------------------------------------------------------


@pytest.mark.parametrize("volume", ["0", "-0.1", "NaN", "Infinity"])
def test_box_spec_volume_must_be_positive_and_finite(volume):
    with pytest.raises(InvalidPackingRulesError):
        BoxSpec(BoxSize.MEDIANA, D(volume))


def test_content_rule_accepts_zero_and_rejects_negative_or_non_finite():
    assert ContentRule(ContentKind.ROPA, D("0")).volume_m3 == 0
    for bad in ("-0.01", "NaN", "Infinity"):
        with pytest.raises(InvalidPackingRulesError):
            ContentRule(ContentKind.ROPA, D(bad))


def test_material_line_requires_positive_quantity():
    line = MaterialLine(Material.CINTA_ADHESIVA, 1, MaterialUnit.ROLLO)
    assert (line.material, line.quantity, line.unit) == (
        Material.CINTA_ADHESIVA,
        1,
        MaterialUnit.ROLLO,
    )
    for bad in (0, -1):
        with pytest.raises(ValueError):
            MaterialLine(Material.CINTA_ADHESIVA, bad, MaterialUnit.ROLLO)


# --- Inmutabilidad -----------------------------------------------------------------------------


def test_rules_are_frozen(packing_rules):
    with pytest.raises(FrozenInstanceError):
        packing_rules.fill_factor = D("0.5")


def test_rules_maps_are_read_only_and_detached_from_the_input():
    source = {k: v for k, v in build_rules().level_multipliers.items()}
    rules = build_rules(level_multipliers=source)
    source[ContentLevel.NORMAL] = D("99")  # el llamante muta su dict
    assert rules.level_multipliers[ContentLevel.NORMAL] == D("1.0")
    with pytest.raises(TypeError):
        rules.level_multipliers[ContentLevel.NORMAL] = D("5")
    with pytest.raises(TypeError):
        rules.boxes[BoxSize.PEQUENA] = None
    with pytest.raises(TypeError):
        rules.item_contents["nuevo"] = ()


def test_rule_tuples_are_immutable_tuples():
    rules = build_rules(item_contents={"mueble_tv": [rule(ContentKind.VARIOS, "0.08")]})
    assert isinstance(rules.item_contents["mueble_tv"], tuple)


def test_kind_packing_is_a_value_object():
    kp = KindPacking(BoxSize.MEDIANA, True)
    assert (kp.box_size, kp.fragile) == (BoxSize.MEDIANA, True)
    assert replace(kp, fragile=False) != kp


def test_default_v100_coefficients_match_5_4():
    m = v100_material_rules()
    assert m.cinta_boxes_per_roll == Decimal(15)
    assert m.manta_min_unit_volume_m3 == Decimal("0.50")
    assert PackingRules.__dataclass_fields__["material_rules"]
