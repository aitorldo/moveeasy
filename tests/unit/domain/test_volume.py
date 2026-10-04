"""Spec 06 RN-1, RN-2, RN-12: cantidades, franjas y volumen calculados por el BACKEND."""

from decimal import Decimal

import pytest

from moveeasy.domain.catalog import CatalogItem
from moveeasy.domain.enums import FillLevel, ItemCategory
from moveeasy.domain.exceptions import InvalidInventoryError
from moveeasy.domain.inventory import Dimensions
from moveeasy.domain.volume import (
    VolumePolicy,
    cap_quantity_by_volume,
    max_quantity_for,
    resolve_quantity,
    volume_from_dimensions,
)

POLICY = VolumePolicy()
LEVELS = {FillLevel.BAJO: 40, FillLevel.MEDIO: 90, FillLevel.ALTO: 140}


def entry(**kw) -> CatalogItem:
    base = {"key": "silla", "name": "Silla", "volume_m3": Decimal("0.2"),
            "category": ItemCategory.MUEBLE, "fragile": False}  # fmt: skip
    base.update(kw)
    return CatalogItem(**base)


SHELF = entry(
    key="libros_estanteria", volume_m3=Decimal("0.001"), category=ItemCategory.LIBROS,
    unit="libro", bulk=True, container="estantería", fill_levels=LEVELS,
)  # fmt: skip
BOOK = entry(key="libro", volume_m3=Decimal("0.001"), category=ItemCategory.LIBROS, bulk=True)


# --- Límites de cantidad (RN-12) ----------------------------------------------------------------


def test_bulk_entries_allow_1000_everything_else_50():
    assert max_quantity_for(BOOK) == 1000
    assert max_quantity_for(entry()) == 50
    assert max_quantity_for(None) == 50  # objeto personalizado


def test_test_bulk_quantity_up_to_1000_and_non_bulk_capped_at_50():
    assert resolve_quantity(BOOK, 1000, None, POLICY).value == 1000
    over = resolve_quantity(BOOK, 5000, None, POLICY)
    assert (over.value, over.clamped) == (1000, True)
    chairs = resolve_quantity(entry(), 120, None, POLICY)
    assert (chairs.value, chairs.clamped) == (50, True)
    assert resolve_quantity(None, 51, None, POLICY).value == 50


@pytest.mark.parametrize("quantity", [0, -3])
def test_non_positive_quantity_is_discarded(quantity):
    assert resolve_quantity(entry(), quantity, None, POLICY) is None


# --- Aproximación y franjas (RN-1) --------------------------------------------------------------


def test_bulk_quantities_are_flagged_approximate_and_mapped_from_buckets():
    by_count = resolve_quantity(BOOK, 70, None, POLICY)
    assert (by_count.value, by_count.approximate) == (70, True)
    exact = resolve_quantity(entry(), 4, None, POLICY)
    assert (exact.value, exact.approximate) == (4, False)


@pytest.mark.parametrize(
    "level,expected", [(FillLevel.BAJO, 40), (FillLevel.MEDIO, 90), (FillLevel.ALTO, 140)]
)
def test_fill_level_maps_to_the_catalog_quantity(level, expected):
    resolved = resolve_quantity(SHELF, 1, level, POLICY)
    assert (resolved.value, resolved.approximate) == (expected, True)


def test_containers_multiply_the_fill_level_quantity_and_are_clamped():
    assert resolve_quantity(SHELF, 2, FillLevel.MEDIO, POLICY).value == 180
    big = resolve_quantity(SHELF, 50, FillLevel.ALTO, POLICY)
    assert (big.value, big.clamped) == (1000, True)


def test_fill_level_wins_over_quantity():
    """El modelo da franja y cantidad: gana la franja (la cantidad cuenta contenedores)."""
    assert resolve_quantity(SHELF, 1, FillLevel.MEDIO, POLICY).value == 90


def test_fill_level_on_an_entry_without_levels_is_ignored():
    resolved = resolve_quantity(entry(), 3, FillLevel.ALTO, POLICY)
    assert (resolved.value, resolved.approximate) == (3, False)


def test_zero_containers_with_a_fill_level_is_discarded():
    assert resolve_quantity(SHELF, 0, FillLevel.MEDIO, POLICY) is None


# --- Volumen sin catalogar (RN-2) ---------------------------------------------------------------


def dims(w, d, h) -> Dimensions:
    return Dimensions(Decimal(w), Decimal(d), Decimal(h))


def test_uncataloged_volume_from_dimensions_is_clamped():
    inside = volume_from_dimensions(dims(100, 50, 40), POLICY)
    assert (inside.value, inside.clamped) == (Decimal("0.2"), False)
    huge = volume_from_dimensions(dims(500, 500, 500), POLICY)
    assert (huge.value, huge.clamped) == (Decimal("3.00"), True)
    tiny = volume_from_dimensions(dims(1, 1, 1), POLICY)
    assert (tiny.value, tiny.clamped) == (Decimal("0.01"), True)


def test_clamp_bounds_come_from_the_policy():
    policy = VolumePolicy(uncataloged_min_m3=Decimal("0.05"), uncataloged_max_m3=Decimal("1"))
    assert volume_from_dimensions(dims(100, 100, 150), policy).value == Decimal("1")
    assert volume_from_dimensions(dims(10, 10, 10), policy).value == Decimal("0.05")


@pytest.mark.parametrize(
    "kw",
    [
        {"uncataloged_min_m3": Decimal(0)},
        {"uncataloged_min_m3": Decimal(2), "uncataloged_max_m3": Decimal(1)},
        {"max_object_volume_m3": Decimal(1)},  # no puede ser menor que un objeto de catálogo máximo
    ],
)
def test_invalid_policies_are_rejected(kw):
    with pytest.raises(InvalidInventoryError):
        VolumePolicy(**kw)


# --- Tope de volumen total por objeto (RN-12) ---------------------------------------------------


def test_total_volume_per_object_cap():
    policy = VolumePolicy(max_object_volume_m3=Decimal("25"))
    ok = cap_quantity_by_volume(8, Decimal("2.8"), policy)
    assert (ok.value, ok.clamped) == (8, False)  # 22,4 m³
    capped = cap_quantity_by_volume(50, Decimal("2.8"), policy)
    assert (capped.value, capped.clamped) == (8, True)  # ⌊25 / 2,8⌋


def test_cap_never_drops_below_one_unit():
    policy = VolumePolicy(max_object_volume_m3=Decimal("5"))
    assert cap_quantity_by_volume(3, Decimal("5"), policy).value == 1
