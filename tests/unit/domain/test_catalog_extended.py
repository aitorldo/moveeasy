"""Spec 06 §6 (CA-12): catálogo ampliado. Invariantes de los campos nuevos, hash de contenido y
búsqueda por nombre o alias."""

from decimal import Decimal

import pytest

from moveeasy.domain.catalog import Catalog, CatalogItem, normalize_search_text
from moveeasy.domain.enums import BoxSize, FillLevel, ItemCategory
from moveeasy.domain.exceptions import InvalidCatalogError

from .conftest import item

OTRO = item("otro", "0.10", ItemCategory.OTRO)
LEVELS = {FillLevel.BAJO: 40, FillLevel.MEDIO: 90, FillLevel.ALTO: 140}


def ext(key="libro", volume="0.001", **kw) -> CatalogItem:
    base = {
        "key": key,
        "name": key.capitalize(),
        "volume_m3": Decimal(volume),
        "category": ItemCategory.LIBROS,
        "fragile": False,
    }
    base.update(kw)
    return CatalogItem(**base)


# --- Valores por defecto: las entradas de la spec 01 no cambian ---------------------------------


def test_legacy_items_get_neutral_defaults():
    legacy = item("silla", "0.20")
    assert (legacy.unit, legacy.boxable, legacy.preferred_box) == ("pieza", False, None)
    extras = (legacy.aliases, legacy.bulk, legacy.container, legacy.fill_levels)
    assert extras == ((), False, None, None)


def test_new_categories_keep_the_four_legacy_values():
    legacy = {"mueble", "electrodomestico", "voluminoso", "otro"}
    assert legacy <= {c.value for c in ItemCategory}
    new = {"libros", "ropa", "textil", "calzado", "cuadros", "espejos", "menaje", "cristaleria"}
    assert new <= {c.value for c in ItemCategory}


# --- Invariantes de fill_levels / bulk / preferred_box -----------------------------------------


def test_fill_levels_valid_item_is_accepted_and_read_only():
    it = ext(bulk=True, container="estantería", fill_levels=LEVELS)
    assert it.fill_levels[FillLevel.MEDIO] == 90
    with pytest.raises(TypeError):
        it.fill_levels[FillLevel.BAJO] = 1  # type: ignore[index]


@pytest.mark.parametrize(
    "levels",
    [
        {FillLevel.BAJO: 40, FillLevel.MEDIO: 40, FillLevel.ALTO: 140},  # bajo < medio < alto
        {FillLevel.BAJO: 90, FillLevel.MEDIO: 40, FillLevel.ALTO: 140},
        {FillLevel.BAJO: 40, FillLevel.MEDIO: 90},  # falta una franja
        {FillLevel.BAJO: 0, FillLevel.MEDIO: 90, FillLevel.ALTO: 140},  # >= 1
        {FillLevel.BAJO: 40, FillLevel.MEDIO: 90, FillLevel.ALTO: 1001},  # <= 1000 (bulk)
        {FillLevel.BAJO: 40, FillLevel.MEDIO: 90, FillLevel.ALTO: 140.5},  # entero
    ],
)
def test_fill_levels_must_be_complete_increasing_integers_up_to_1000(levels):
    with pytest.raises(InvalidCatalogError, match="fill_levels"):
        ext(bulk=True, container="estantería", fill_levels=levels)


def test_fill_levels_require_bulk_and_container():
    with pytest.raises(InvalidCatalogError, match="bulk"):
        ext(bulk=False, container="estantería", fill_levels=LEVELS)
    with pytest.raises(InvalidCatalogError, match="container"):
        ext(bulk=True, container=None, fill_levels=LEVELS)


def test_preferred_box_requires_boxable():
    assert ext(boxable=True, preferred_box=BoxSize.PEQUENA).preferred_box is BoxSize.PEQUENA
    with pytest.raises(InvalidCatalogError, match="preferred_box"):
        ext(boxable=False, preferred_box=BoxSize.PEQUENA)


@pytest.mark.parametrize("unit", ["", "x" * 31, "pie\x00za"])
def test_unit_must_be_short_text_without_control_chars(unit):
    with pytest.raises(InvalidCatalogError, match="unit"):
        ext(unit=unit)


@pytest.mark.parametrize("alias", ["", " ", "x" * 41, "a\x00b"])
def test_aliases_must_be_short_text_without_control_chars(alias):
    with pytest.raises(InvalidCatalogError, match="alias"):
        ext(aliases=(alias,))


# --- Alias únicos (insensibles a mayúsculas y tildes) -------------------------------------------


def test_alias_cannot_repeat_across_items():
    a = ext("libro", aliases=("Novela",))
    b = ext("revista", aliases=("novela",))
    with pytest.raises(InvalidCatalogError, match="alias"):
        Catalog("1.0.0", [a, b, OTRO])


def test_alias_cannot_equal_another_items_key_or_name():
    with pytest.raises(InvalidCatalogError, match="alias"):
        Catalog("1.0.0", [ext("libro"), ext("revista", aliases=("Libro",)), OTRO])


def test_alias_matching_ignores_accents():
    a = ext("libro", aliases=("Lápiz",))
    b = ext("pluma", aliases=("lapiz",))
    with pytest.raises(InvalidCatalogError, match="alias"):
        Catalog("1.0.0", [a, b, OTRO])


# --- content_hash -------------------------------------------------------------------------------


def make(*items, version="1.0.0") -> Catalog:
    return Catalog(version, [*items, OTRO])


def test_content_hash_is_stable_hex_sha256():
    h = make(ext("libro")).content_hash
    assert h == make(ext("libro")).content_hash
    assert len(h) == 64 and set(h) <= set("0123456789abcdef")


def test_content_hash_ignores_version_item_order_and_decimal_spelling():
    a = make(ext("libro", "0.001"), ext("revista", "0.0005"), version="1.0.0")
    b = make(ext("revista", "0.00050"), ext("libro", "0.0010"), version="9.9.9")
    assert a.content_hash == b.content_hash


@pytest.mark.parametrize(
    "changed",
    [
        ext("libro", "0.002"),
        ext("libro", fragile=True),
        ext("libro", name="Otro nombre"),
        ext("libro", boxable=True),
        ext("libro", unit="tomo"),
        ext("libro", aliases=("novela",)),
        ext("libro", category=ItemCategory.OFICINA),
        ext("libro", bulk=True),
    ],
)
def test_content_hash_changes_when_any_functional_field_changes(changed):
    assert make(changed).content_hash != make(ext("libro")).content_hash


def test_content_hash_changes_with_fill_levels_and_container():
    base = ext("libro", bulk=True, container="estantería", fill_levels=LEVELS)
    other = ext(
        "libro",
        bulk=True,
        container="estantería",
        fill_levels={FillLevel.BAJO: 40, FillLevel.MEDIO: 91, FillLevel.ALTO: 140},
    )
    assert make(base).content_hash != make(other).content_hash


# --- Búsqueda -----------------------------------------------------------------------------------


@pytest.fixture
def searchable() -> Catalog:
    return make(
        ext("libros_estanteria", name="Libros en estantería", aliases=("biblioteca", "novelas")),
        ext("cuadro_pequeno", name="Cuadro pequeño", category=ItemCategory.CUADROS),
        ext("silla_oficina", name="Silla de oficina", category=ItemCategory.OFICINA),
    )


def keys(found) -> list[str]:
    return [i.key for i in found]


def test_normalize_search_text_casefolds_and_strips_accents():
    assert normalize_search_text("  ESTANTERÍA\tpequeña ") == "estanteria pequena"


@pytest.mark.parametrize("query", [None, "", "   "])
def test_empty_query_returns_everything_in_catalog_order(searchable, query):
    assert keys(searchable.search(query)) == [*searchable.keys]


def test_search_matches_name_ignoring_case_and_accents(searchable):
    assert keys(searchable.search("ESTANTERIA")) == ["libros_estanteria"]
    assert keys(searchable.search("pequeño")) == ["cuadro_pequeno"]


def test_search_matches_aliases_and_keys(searchable):
    assert keys(searchable.search("biblioteca")) == ["libros_estanteria"]
    assert keys(searchable.search("silla_oficina")) == ["silla_oficina"]


def test_search_requires_every_word(searchable):
    assert keys(searchable.search("silla oficina")) == ["silla_oficina"]
    assert searchable.search("silla estanteria") == []


def test_search_with_no_match_returns_empty_list(searchable):
    assert searchable.search("jacuzzi") == []


def test_search_treats_query_as_plain_text_not_pattern(searchable):
    assert searchable.search(".*") == []
    assert searchable.search("%") == []
