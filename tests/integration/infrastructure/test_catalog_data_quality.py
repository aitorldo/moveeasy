"""Calidad de los DATOS de `data/volume_catalog.json` v2 (spec 06 §6, CA-12).

Aquí se comprueba el contenido del catálogo, no el cargador. Cada valor nuevo documenta su
hipótesis (`basis`: dimensiones × multiplicador) y estos tests la recalculan. Si añades una entrada
y falla alguno, el mensaje dice qué falta.
"""

import json
from decimal import Decimal
from math import prod

import pytest

from moveeasy.domain.catalog import Catalog, CatalogItem
from moveeasy.domain.constants import (
    CATALOG_VOLUME_MAX_M3,
    CATALOG_VOLUME_MIN_M3,
    MAX_BULK_QUANTITY,
)
from moveeasy.domain.enums import BoxSize, FillLevel, ItemCategory
from moveeasy.infrastructure.catalog import DEFAULT_CATALOG_PATH, JsonCatalogRepository
from moveeasy.infrastructure.packing_rules import (
    DEFAULT_PACKING_RULES_PATH,
    JsonPackingRulesRepository,
)

# Las 32 entradas de la spec 01 v1.0.0: no llevan `basis` (son volúmenes orientativos de embalaje)
LEGACY_COUNT = 32
BASIS_TOLERANCE = Decimal("0.25")  # el redondeo del catálogo no debe alejarse más de un 25 %
LONGEST_BOX_SIDE_CM = 60  # caja grande 60×40×40


@pytest.fixture(scope="module")
def raw() -> dict:
    return json.loads(DEFAULT_CATALOG_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return JsonCatalogRepository(DEFAULT_CATALOG_PATH).get_catalog()


@pytest.fixture(scope="module")
def raw_by_key(raw) -> dict[str, dict]:
    return {i["key"]: i for i in raw["items"]}


@pytest.fixture(scope="module")
def new_items(raw, catalog) -> list[CatalogItem]:
    legacy = {i["key"] for i in raw["items"][:LEGACY_COUNT]}
    return [catalog.get(k) for k in catalog.keys if k not in legacy]


# Rango por (categoría, unidad): (mínimo, máximo) del volumen UNITARIO en m³. Un par ausente aquí
# hace fallar el test: quien añada una unidad nueva debe razonar su rango. Tope del máximo global:
# CATALOG_VOLUME_MAX_M3 (un armario grande como paralelepípedo envolvente puede pasar de 3 m³).
UNIT_RANGES: dict[tuple[str, str], tuple[str, str]] = {
    # --- spec 01 v1.0.0 (envolvente de embalaje de muebles y electrodomésticos) ---
    ("mueble", "pieza"): ("0.10", "3.50"),
    ("electrodomestico", "pieza"): ("0.05", "1.50"),
    ("voluminoso", "pieza"): ("0.05", "1.00"),
    ("otro", "pieza"): ("0.05", "0.50"),
    # --- spec 06 ---
    ("libros", "libro"): ("0.0001", "0.01"),
    ("ropa", "fardo"): ("0.005", "0.03"),
    ("textil", "juego"): ("0.01", "0.08"),
    ("textil", "pieza"): ("0.005", "0.06"),
    ("textil", "pila"): ("0.005", "0.04"),
    ("calzado", "par"): ("0.002", "0.015"),
    ("cuadros", "pieza"): ("0.001", "0.08"),
    ("espejos", "pieza"): ("0.001", "0.05"),
    ("menaje", "juego"): ("0.001", "0.05"),
    ("menaje", "cajon"): ("0.005", "0.04"),
    ("cristaleria", "pieza"): ("0.0003", "0.005"),
    ("electrodomestico_pequeno", "pieza"): ("0.002", "0.05"),
    ("electronica", "pieza"): ("0.001", "0.06"),
    ("electronica", "caja"): ("0.001", "0.02"),
    ("juguetes", "caja"): ("0.01", "0.06"),
    ("juguetes", "pieza"): ("0.001", "0.02"),
    ("decoracion", "pieza"): ("0.0005", "0.02"),
    ("decoracion", "caja"): ("0.005", "0.04"),
    ("plantas", "pieza"): ("0.005", "0.15"),
    ("oficina", "pieza"): ("0.002", "0.02"),
    ("oficina", "caja"): ("0.005", "0.04"),
}

# Máximo del volumen TOTAL de un contenedor con fill_levels (franja alta), por (categoría, unidad):
# una estantería de libros o un armario de ropa tienen otro orden de magnitud que un libro suelto.
FILLED_MAX: dict[tuple[str, str], str] = {
    ("libros", "libro"): "0.25",  # estantería llena
    ("ropa", "fardo"): "1.50",  # vestidor lleno
}


def _unit_volume(it: CatalogItem) -> Decimal:
    return it.volume_m3


def test_there_are_71_entries_and_32_legacy_ones_are_unchanged(raw, catalog):
    assert catalog.version == "2.0.0"
    assert len(catalog.keys) == 71
    legacy = raw["items"][:LEGACY_COUNT]
    assert [i["key"] for i in legacy][0] == "sofa_3_plazas"
    for entry in legacy:
        it = catalog.get(entry["key"])
        assert (it.unit, it.boxable, it.preferred_box, it.bulk) == ("pieza", False, None, False)


def test_all_volumes_are_inside_the_global_range(catalog):
    for key in catalog.keys:
        v = catalog.get(key).volume_m3
        assert CATALOG_VOLUME_MIN_M3 <= v <= CATALOG_VOLUME_MAX_M3, key


def test_floor_allows_a_pocket_book():
    assert Decimal("0.0004") >= CATALOG_VOLUME_MIN_M3 == Decimal("0.0001")


def test_every_category_unit_pair_has_a_documented_range(catalog):
    missing = {(catalog.get(k).category.value, catalog.get(k).unit) for k in catalog.keys}
    missing -= set(UNIT_RANGES)
    assert not missing, f"añade un rango a UNIT_RANGES para: {sorted(missing)}"


def test_unit_volumes_are_inside_their_category_unit_range(catalog):
    for key in catalog.keys:
        it = catalog.get(key)
        lo, hi = UNIT_RANGES[(it.category.value, it.unit)]
        assert Decimal(lo) <= it.volume_m3 <= Decimal(hi), (
            f"{key}: {it.volume_m3} fuera de [{lo}, {hi}] para {(it.category.value, it.unit)}"
        )


def test_fill_levels_are_ordered_and_their_total_volume_is_plausible(catalog):
    with_levels = [catalog.get(k) for k in catalog.keys if catalog.get(k).fill_levels]
    assert {i.key for i in with_levels} >= {
        "libros_estanteria",
        "ropa_armario_1_puerta",
        "ropa_armario_2_puertas",
        "ropa_armario_3_puertas",
        "ropa_vestidor",
        "ropa_comoda",
    }
    for it in with_levels:
        lv = it.fill_levels
        assert lv[FillLevel.BAJO] < lv[FillLevel.MEDIO] < lv[FillLevel.ALTO], it.key
        assert lv[FillLevel.ALTO] <= MAX_BULK_QUANTITY, it.key
        cap = Decimal(FILLED_MAX[(it.category.value, it.unit)])
        assert lv[FillLevel.ALTO] * it.volume_m3 <= cap, it.key


def test_clothes_medium_level_matches_spec_02_wardrobe_profiles(catalog):
    """Trazabilidad con la spec 02 §7.2 (nivel normal): armario 2p 0,30, 3p 0,45, cómoda 0,15."""
    expected = {
        "ropa_armario_2_puertas": "0.30",
        "ropa_armario_3_puertas": "0.45",
        "ropa_comoda": "0.15",
        "ropa_armario_1_puerta": "0.15",
        "ropa_vestidor": "0.90",
    }
    for key, volume in expected.items():
        it = catalog.get(key)
        assert it.fill_levels[FillLevel.MEDIO] * it.volume_m3 == Decimal(volume), key
        # franjas = multiplicadores de nivel de la spec 02 (0,6 / 1,0 / 1,5)
        assert it.fill_levels[FillLevel.BAJO] * it.volume_m3 == Decimal(volume) * Decimal("0.6")
        assert it.fill_levels[FillLevel.ALTO] * it.volume_m3 == Decimal(volume) * Decimal("1.5")


def test_every_new_entry_documents_its_hypothesis(new_items, raw_by_key):
    assert len(new_items) == 39
    for it in new_items:
        basis = raw_by_key[it.key].get("basis")
        assert basis, f"{it.key}: falta `basis` (dimensiones × multiplicador)"
        assert basis["parts"] and basis["note"], it.key


def test_unit_volume_matches_its_documented_dimensions(new_items, raw_by_key):
    for it in new_items:
        basis = raw_by_key[it.key]["basis"]
        computed = sum(
            (
                Decimal(str(p.get("count", 1)))
                * Decimal(str(p.get("multiplier", 1)))
                * Decimal(prod(p["dimensions_cm"]))
                / Decimal(1_000_000)
                for p in basis["parts"]
            ),
            Decimal(0),
        )
        tolerance = Decimal(str(basis.get("tolerance", BASIS_TOLERANCE)))
        assert tolerance <= Decimal("0.35"), f"{it.key}: tolerancia excesiva"
        assert abs(computed - it.volume_m3) <= tolerance * it.volume_m3, (
            f"{it.key}: catálogo {it.volume_m3} frente a {computed:.5f} calculado con su `basis`"
        )


def test_boxable_flag_is_consistent_with_dimensions_and_box_capacity(new_items, raw_by_key):
    rules = JsonPackingRulesRepository(DEFAULT_PACKING_RULES_PATH).get_rules()
    largest = (
        max(spec.volume_m3 for spec in rules.boxes.values()) * rules.fill_factor
    )  # capacidad útil de la caja grande
    for it in new_items:
        parts = raw_by_key[it.key]["basis"]["parts"]
        longest = max(max(p["dimensions_cm"]) for p in parts)
        if it.category is ItemCategory.PLANTAS:
            assert not it.boxable, f"{it.key}: las plantas no van en caja"
        elif it.boxable:
            assert it.volume_m3 <= largest, f"{it.key}: no cabe en la caja grande"
            assert it.preferred_box is not None, f"{it.key}: falta preferred_box"
            if len(parts) == 1:  # una sola pieza rígida: su lado largo debe caber en la caja
                assert longest <= LONGEST_BOX_SIDE_CM, f"{it.key}: lado largo {longest} cm"
        else:
            assert it.preferred_box is None, it.key


def test_preferred_box_can_hold_one_unit(new_items):
    rules = JsonPackingRulesRepository(DEFAULT_PACKING_RULES_PATH).get_rules()
    for it in new_items:
        if it.boxable and it.preferred_box is not None:
            useful = rules.boxes[it.preferred_box].volume_m3 * rules.fill_factor
            assert it.volume_m3 <= useful, f"{it.key}: no cabe en su caja preferida"


def test_oversized_pictures_and_mirrors_are_not_boxable(catalog):
    for key in ("cuadro_mediano", "cuadro_grande", "espejo_mediano", "espejo_grande"):
        assert catalog.get(key).boxable is False, key
    for key in ("cuadro_pequeno", "espejo_pequeno"):
        assert catalog.get(key).boxable is True, key
        assert catalog.get(key).fragile is True, key


def test_bulk_entries_are_exactly_books_and_clothes(catalog):
    bulk = {k for k in catalog.keys if catalog.get(k).bulk}
    assert bulk == {
        "libro",
        "libros_estanteria",
        "ropa_armario_1_puerta",
        "ropa_armario_2_puertas",
        "ropa_armario_3_puertas",
        "ropa_vestidor",
        "ropa_comoda",
    }


def test_new_entries_have_aliases_and_every_alias_is_unique(catalog, new_items):
    for it in new_items:
        assert it.aliases, f"{it.key}: sin alias"
    # La unicidad (normalizada) ya la exige Catalog al cargar; aquí solo se deja constancia.
    assert len(catalog.keys) == 71


def test_default_box_sizes_follow_the_content_kind_of_spec_02(catalog):
    """libros → pequeña; ropa y textil → grande (spec 02 §7.2, `kind_packing`)."""
    for key in ("libro", "libros_estanteria", "archivador"):
        assert catalog.get(key).preferred_box is BoxSize.PEQUENA, key
    for key in ("ropa_armario_2_puertas", "ropa_cama_juego", "almohada", "toallas_pila"):
        assert catalog.get(key).preferred_box is BoxSize.GRANDE, key
