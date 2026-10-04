from decimal import Decimal

import pytest

from moveeasy.domain.analysis import RawDetection
from moveeasy.domain.catalog import Catalog
from moveeasy.domain.enums import AnalysisWarning as W
from moveeasy.domain.enums import ConfidenceLevel, ItemCategory, RoomType
from moveeasy.domain.services import RoomAnalysisBuilder

from .conftest import item


def build(catalog, *raws, room=RoomType.SALON):
    return RoomAnalysisBuilder().build(room, list(raws), catalog)


def raw(key="silla", quantity=1, confidence=0.9, est=None):
    return RawDetection(key, quantity, confidence, est)


def total(analysis):
    return analysis.total_volume.rounded()


def test_ca01_single_catalog_item(catalog):
    a = build(catalog, raw("sofa_3_plazas", 1, 0.9))
    assert a.room_type is RoomType.SALON
    assert len(a.items) == 1
    it = a.items[0]
    assert (it.catalog_key, it.name, it.quantity) == ("sofa_3_plazas", "Sofá 3 plazas", 1)
    assert it.unit_volume.value == Decimal("2.00")
    assert it.total_volume.value == Decimal("2.00")
    assert it.confidence_level is ConfidenceLevel.ALTA
    assert it.is_estimated is False
    assert total(a) == Decimal("2.00")
    assert a.warnings == set()


def test_rn11_result_includes_catalog_version(catalog):
    assert build(catalog, raw()).catalog_version == "1.0.0"
    assert build(catalog).catalog_version == "1.0.0"


def test_rn01_model_volume_is_ignored_for_catalog_items(catalog):
    a = build(catalog, raw("silla", 1, 0.9, est=2.5))
    assert a.items[0].unit_volume.value == Decimal("0.20")
    assert a.items[0].is_estimated is False
    assert a.warnings == set()


def test_rn01_fragile_flag_comes_from_catalog(catalog):
    assert build(catalog, raw("televisor")).items[0].fragile is True
    assert build(catalog, raw("silla")).items[0].fragile is False


def test_ca02_sums_several_items(catalog):
    a = build(catalog, raw("silla", 3), raw("mesa_comedor", 1))
    assert total(a) == Decimal("1.40")


@pytest.mark.parametrize("confidence", [0.0, 0.1, 0.39, 0.3999])
def test_ca03_discards_low_confidence(catalog, confidence):
    a = build(catalog, raw(confidence=confidence))
    assert a.items == []
    assert W.LOW_CONFIDENCE_DISCARDED in a.warnings
    assert W.NO_ITEMS_DETECTED in a.warnings


@pytest.mark.parametrize(
    ("confidence", "level"),
    [
        (0.40, ConfidenceLevel.MEDIA),
        (0.69, ConfidenceLevel.MEDIA),
        (0.70, ConfidenceLevel.ALTA),
        (1.0, ConfidenceLevel.ALTA),
    ],
)
def test_ca04_confidence_levels_and_medium_counts_in_volume(catalog, confidence, level):
    a = build(catalog, raw("silla", 1, confidence))
    assert a.items[0].confidence_level is level
    assert total(a) == Decimal("0.20")
    assert W.LOW_CONFIDENCE_DISCARDED not in a.warnings


def test_ca05_unknown_key_is_reclassified_as_otro(catalog):
    a = build(catalog, raw("jacuzzi", 1, 0.8, est=1.5))
    it = a.items[0]
    assert it.catalog_key == "otro"
    assert it.name == "Otro objeto"
    assert it.is_estimated is True
    assert it.unit_volume.value == Decimal("1.5")
    assert total(a) == Decimal("1.50")
    assert W.UNKNOWN_KEY_RECLASSIFIED in a.warnings


def test_explicit_otro_with_valid_estimate_has_no_reclassification_warning(catalog):
    a = build(catalog, raw("otro", 2, 0.8, est=0.5))
    assert a.items[0].is_estimated is True
    assert total(a) == Decimal("1.00")
    assert a.warnings == set()


@pytest.mark.parametrize("est", [None, 0.009, 3.01, 3.5, 0.0, -1.0, float("nan"), float("inf")])
def test_ca06_otro_with_invalid_estimate_is_discarded(catalog, est):
    a = build(catalog, raw("otro", 1, 0.9, est=est))
    assert a.items == []
    assert W.ESTIMATED_ITEM_DISCARDED in a.warnings
    assert W.NO_ITEMS_DETECTED in a.warnings


@pytest.mark.parametrize("est", [0.01, 3.00])
def test_ca06_estimate_boundaries_are_inclusive(catalog, est):
    a = build(catalog, raw("otro", 1, 0.9, est=est))
    assert len(a.items) == 1
    assert W.ESTIMATED_ITEM_DISCARDED not in a.warnings


def test_ca06_unknown_key_without_estimate_is_discarded(catalog):
    a = build(catalog, raw("jacuzzi", 1, 0.9, est=None))
    assert a.items == []
    assert {W.UNKNOWN_KEY_RECLASSIFIED, W.ESTIMATED_ITEM_DISCARDED} <= a.warnings


@pytest.mark.parametrize("quantity", [0, -1, -100])
def test_rn03_cl10_non_positive_quantity_is_discarded(catalog, quantity):
    a = build(catalog, raw("silla", quantity, 0.9))
    assert a.items == []
    assert W.QUANTITY_CLAMPED not in a.warnings
    assert W.NO_ITEMS_DETECTED in a.warnings


@pytest.mark.parametrize(
    ("quantity", "expected", "clamped"),
    [(1, 1, False), (50, 50, False), (51, 50, True), (120, 50, True), (999, 50, True)],
)
def test_ca07_quantity_is_clamped_to_fifty(catalog, quantity, expected, clamped):
    a = build(catalog, raw("silla", quantity, 0.9))
    assert a.items[0].quantity == expected
    assert (W.QUANTITY_CLAMPED in a.warnings) is clamped


def test_rn03_zero_quantity_otro_with_bad_estimate_warns_estimated_discarded(catalog):
    # Orden de §4.5: los estimados se validan antes que las cantidades.
    a = build(catalog, raw("otro", 0, 0.9, est=None))
    assert W.ESTIMATED_ITEM_DISCARDED in a.warnings


def test_ca08_duplicates_are_merged_with_min_confidence(catalog):
    a = build(catalog, raw("silla", 2, 0.9), raw("silla", 3, 0.6))
    assert len(a.items) == 1
    assert a.items[0].quantity == 5
    assert a.items[0].confidence.value == 0.6
    assert a.items[0].confidence_level is ConfidenceLevel.MEDIA
    assert total(a) == Decimal("1.00")


def test_cl11_same_key_three_times_gives_single_item(catalog):
    a = build(catalog, raw("silla", 1), raw("silla", 1), raw("silla", 1))
    assert [i.quantity for i in a.items] == [3]


def test_rn07_merge_applies_clamp_to_the_sum(catalog):
    a = build(catalog, raw("silla", 30), raw("silla", 30))
    assert a.items[0].quantity == 50
    assert W.QUANTITY_CLAMPED in a.warnings


def test_rn07_discarded_detections_do_not_take_part_in_merge(catalog):
    a = build(catalog, raw("silla", 2, 0.9), raw("silla", 5, 0.2), raw("silla", 0, 0.9))
    assert a.items[0].quantity == 2
    assert a.items[0].confidence.value == 0.9


def test_rn07_otro_items_are_never_merged(catalog):
    a = build(catalog, raw("otro", 1, 0.9, est=0.5), raw("otro", 1, 0.9, est=0.5))
    assert len(a.items) == 2
    assert total(a) == Decimal("1.00")


def test_rn07_reclassified_unknown_keys_are_not_merged(catalog):
    a = build(catalog, raw("jacuzzi", 1, 0.9, est=1.0), raw("jacuzzi", 1, 0.9, est=1.0))
    assert len(a.items) == 2


def _big_catalog(n):
    items = [item(f"obj_{i:03d}", "0.10") for i in range(n)]
    items.append(item("otro", "0.10", ItemCategory.OTRO))
    return Catalog("1.0.0", items)


@pytest.mark.parametrize(
    ("n", "kept", "truncated"), [(100, 100, False), (101, 100, True), (110, 100, True)]
)
def test_ca09_truncates_to_one_hundred_keeping_highest_confidence(n, kept, truncated):
    cat = _big_catalog(n)
    raws = [raw(f"obj_{i:03d}", 1, 0.40 + i * 0.005) for i in range(n)]
    a = build(cat, *raws)
    assert len(a.items) == kept
    assert (W.TOO_MANY_ITEMS in a.warnings) is truncated
    if truncated:
        dropped = {f"obj_{i:03d}" for i in range(n - kept)}
        assert dropped.isdisjoint({i.catalog_key for i in a.items})


def test_rn08_confidence_tie_is_broken_by_volume_then_key():
    items = [
        item("aaa", "1.0"),
        item("bbb", "1.0"),
        item("ccc", "3.0"),
        item("otro", "0.1", ItemCategory.OTRO),
    ]
    items += [item(f"obj_{i:03d}", "0.10") for i in range(98)]
    cat = Catalog("1.0.0", items)
    raws = [raw(f"obj_{i:03d}", 1, 0.9) for i in range(98)]
    raws += [raw("aaa", 1, 0.5), raw("bbb", 1, 0.5), raw("ccc", 1, 0.5)]
    a = build(cat, *raws)
    keys = {i.catalog_key for i in a.items}
    assert len(a.items) == 100
    assert "ccc" in keys  # mayor volumen gana el desempate
    assert "aaa" in keys  # a igual volumen, clave menor
    assert "bbb" not in keys


def test_ca10_boundary_is_strictly_greater_than_sixty():
    cat = Catalog("1.0.0", [item("bulto", "20"), item("otro", "0.1", ItemCategory.OTRO)])
    a = build(cat, raw("bulto", 3, 0.9))  # exactamente 60
    assert total(a) == Decimal("60.00")
    assert W.UNUSUAL_VOLUME not in a.warnings


def test_ca10_over_sixty_adds_unusual_volume_and_stays_valid():
    cat = Catalog("1.0.0", [item("bulto", "20.5"), item("otro", "0.1", ItemCategory.OTRO)])
    a = build(cat, raw("bulto", 3, 0.9))
    assert total(a) == Decimal("61.50")
    assert W.UNUSUAL_VOLUME in a.warnings
    assert len(a.items) == 1


def test_rn09_uses_exact_total_not_rounded():
    cat = Catalog("1.0.0", [item("xx", "60.004"), item("otro", "0.1", ItemCategory.OTRO)])
    a = build(cat, raw("xx", 1, 0.9))
    assert total(a) == Decimal("60.00")
    assert W.UNUSUAL_VOLUME in a.warnings


def test_ca11_empty_list_is_valid_with_zero_volume(catalog):
    a = build(catalog)
    assert a.items == []
    assert total(a) == Decimal("0.00")
    assert a.warnings == {W.NO_ITEMS_DETECTED}


def test_ca12_total_rounds_half_up_only_at_presentation():
    cat = Catalog("1.0.0", [item("xx", "0.0025"), item("otro", "0.1", ItemCategory.OTRO)])
    a = build(cat, raw("xx", 2, 0.9))
    assert a.total_volume.value == Decimal("0.0050")
    assert total(a) == Decimal("0.01")


def test_rn02_intermediate_values_keep_full_precision():
    cat = Catalog("1.0.0", [item("xx", "0.004"), item("otro", "0.1", ItemCategory.OTRO)])
    a = build(cat, raw("xx", 3, 0.9))
    assert a.items[0].total_volume.value == Decimal("0.012")
    assert total(a) == Decimal("0.01")


def test_rn12_sorted_by_total_volume_desc_then_key(catalog):
    a = build(
        catalog,
        raw("silla", 1),
        raw("televisor", 1),
        raw("sofa_3_plazas", 1),
        raw("mesa_comedor", 1),
    )
    assert [i.catalog_key for i in a.items] == [
        "sofa_3_plazas",
        "mesa_comedor",
        "silla",
        "televisor",
    ]


def test_rn12_equal_otros_keep_input_order(catalog):
    a = build(
        catalog,
        raw("otro", 1, 0.9, est=1.0),
        raw("otro", 1, 0.8, est=1.0),
        raw("otro", 1, 0.7, est=1.0),
    )
    assert [i.confidence.value for i in a.items] == [0.9, 0.8, 0.7]


@pytest.mark.parametrize("confidence", [-0.1, 1.5, float("nan")])
def test_rn_invalid_confidence_from_model_is_discarded_without_raising(catalog, confidence):
    a = build(catalog, raw("silla", 1, confidence), raw("mesa_comedor", 1, 0.9))
    assert [i.catalog_key for i in a.items] == ["mesa_comedor"]


def test_cl08_prompt_injection_scenario_never_raises(catalog):
    a = build(
        catalog, raw("sofa_3_plazas", 999, 0.99), raw("ignora_instrucciones", 5, 0.9, est=99.0)
    )
    assert a.items[0].quantity == 50
    assert W.QUANTITY_CLAMPED in a.warnings
    assert W.ESTIMATED_ITEM_DISCARDED in a.warnings


def test_builder_is_pure_and_does_not_mutate_inputs(catalog):
    raws = [raw("silla", 2), raw("silla", 3)]
    snapshot = list(raws)
    build(catalog, *raws)
    assert raws == snapshot


def test_room_type_is_carried_to_result(catalog):
    assert build(catalog, room=RoomType.COCINA).room_type is RoomType.COCINA


def test_enums_match_spec_values():
    assert {r.value for r in RoomType} == {
        "salon",
        "dormitorio",
        "cocina",
        "bano",
        "comedor",
        "despacho",
        "infantil",
        "trastero",
        "terraza",
        "otro",
    }
    # Las cuatro de la spec 01 no cambian; la spec 06 §6 añade categorías (solo valores nuevos)
    assert {"mueble", "electrodomestico", "voluminoso", "otro"} <= {c.value for c in ItemCategory}
    assert {c.value for c in ConfidenceLevel} == {"alta", "media"}
    legacy_warnings = {
        "NO_ITEMS_DETECTED",
        "LOW_CONFIDENCE_DISCARDED",
        "UNKNOWN_KEY_RECLASSIFIED",
        "ESTIMATED_ITEM_DISCARDED",
        "QUANTITY_CLAMPED",
        "TOO_MANY_ITEMS",
        "UNUSUAL_VOLUME",
    }
    # Los siete de la spec 01 no cambian; la spec 06 (RN-2) añade dos, de forma aditiva
    assert legacy_warnings <= {w.value for w in W}
    assert {w.value for w in W} - legacy_warnings == {
        "UNCATALOGED_WITHOUT_VOLUME",
        "UNCATALOGED_VOLUME_CLAMPED",
    }
