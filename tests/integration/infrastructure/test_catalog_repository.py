import json
from decimal import Decimal

import pytest

from moveeasy.domain.catalog import Catalog
from moveeasy.domain.constants import SEMVER_PATTERN
from moveeasy.domain.enums import ItemCategory
from moveeasy.infrastructure.catalog import (
    DEFAULT_CATALOG_PATH,
    CatalogLoadError,
    JsonCatalogRepository,
)


def write(tmp_path, content) -> str:
    path = tmp_path / "catalog.json"
    path.write_text(content if isinstance(content, str) else json.dumps(content), "utf-8")
    return path


def valid(**overrides):
    data = {
        "version": "1.0.0",
        "items": [
            {
                "key": "silla",
                "name": "Silla",
                "volume_m3": 0.2,
                "category": "mueble",
                "fragile": False,
            },
            {"key": "otro", "name": "Otro", "volume_m3": 0.1, "category": "otro", "fragile": False},
        ],
    }
    data.update(overrides)
    return data


def test_ca18_repo_catalog_loads_and_version_is_semver():
    catalog = JsonCatalogRepository(DEFAULT_CATALOG_PATH).get_catalog()
    assert isinstance(catalog, Catalog)
    assert SEMVER_PATTERN.fullmatch(catalog.version)
    assert catalog.version == "2.0.0"  # spec 06: catálogo ampliado (v1.0.0 = spec 01)
    assert len(catalog.keys) == 71
    assert "otro" in catalog


def test_ca18_repo_catalog_matches_spec_table_samples():
    catalog = JsonCatalogRepository(DEFAULT_CATALOG_PATH).get_catalog()
    sofa = catalog.get("sofa_3_plazas")
    assert (sofa.name, sofa.volume_m3, sofa.category) == (
        "Sofá 3 plazas",
        Decimal("2.0"),
        ItemCategory.MUEBLE,
    )
    assert catalog.get("microondas").volume_m3 == Decimal("0.06")  # sin error de float
    assert catalog.get("microondas").fragile is True
    assert catalog.get("televisor").category is ItemCategory.ELECTRODOMESTICO


def test_ca18_get_catalog_returns_in_memory_object(tmp_path):
    repo = JsonCatalogRepository(write(tmp_path, valid()))
    assert repo.get_catalog() is repo.get_catalog()


@pytest.mark.parametrize(
    "content",
    [
        "{no es json",
        "",
        "[]",
        {"items": []},  # falta version
        valid(items=[]),  # sin 'otro' (invariante de dominio)
        valid(version="uno"),  # no semver
        valid(extra="x"),  # campo desconocido
        valid(
            items=[
                {"key": "otro", "name": "O", "volume_m3": 0, "category": "otro", "fragile": False}
            ]
        ),
        valid(
            items=[
                {"key": "otro", "name": "O", "volume_m3": 0.1, "category": "nave", "fragile": False}
            ]
        ),
        valid(
            items=[
                {"key": "Otro", "name": "O", "volume_m3": 0.1, "category": "otro", "fragile": False}
            ]
        ),
        valid(items=[{"key": "otro", "name": "O", "volume_m3": 0.1, "category": "otro"}]),
    ],
)
def test_ca18_invalid_catalog_prevents_startup(tmp_path, content):
    with pytest.raises(CatalogLoadError):
        JsonCatalogRepository(write(tmp_path, content))


def test_ca18_duplicate_keys_prevent_startup(tmp_path):
    item = {"key": "otro", "name": "O", "volume_m3": 0.1, "category": "otro", "fragile": False}
    with pytest.raises(CatalogLoadError):
        JsonCatalogRepository(write(tmp_path, valid(items=[item, item])))


def test_ca18_missing_file_prevents_startup(tmp_path):
    with pytest.raises(CatalogLoadError):
        JsonCatalogRepository(tmp_path / "no_existe.json")


# --- Spec 06 §6 (CA-12): campos nuevos y validación al arrancar ----------------------------------


def _new_item(**overrides):
    data = {
        "key": "libro",
        "name": "Libro",
        "volume_m3": 0.001,
        "category": "libros",
        "fragile": False,
        "unit": "libro",
        "boxable": True,
        "preferred_box": "pequena",
        "aliases": ["novela"],
    }
    data.update(overrides)
    return data


def _with(item):
    data = valid()
    data["items"] = [item, *data["items"]]
    return data


def test_loads_new_fields(tmp_path):
    levels = {"bajo": 40, "medio": 90, "alto": 140}
    repo = JsonCatalogRepository(
        write(
            tmp_path,
            _with(
                _new_item(
                    key="libros_estanteria",
                    bulk=True,
                    container="estantería",
                    fill_levels=levels,
                    basis={"parts": [{"dimensions_cm": [22, 15, 3]}], "note": "libro medio"},
                )
            ),
        )
    )
    it = repo.get_catalog().get("libros_estanteria")
    assert (it.unit, it.boxable, it.preferred_box.value, it.aliases) == (
        "libro",
        True,
        "pequena",
        ("novela",),
    )
    assert it.bulk and it.container == "estantería"
    assert {k.value: v for k, v in it.fill_levels.items()} == levels


def test_legacy_entries_without_new_fields_still_load(tmp_path):
    it = JsonCatalogRepository(write(tmp_path, valid())).get_catalog().get("silla")
    assert (it.unit, it.boxable, it.bulk, it.fill_levels) == ("pieza", False, False, None)


@pytest.mark.parametrize(
    "item",
    [
        _new_item(volume_m3=0.00009),  # por debajo del suelo (0,0001)
        _new_item(volume_m3=5.01),  # por encima del techo (5 m³)
        _new_item(category="inventada"),
        _new_item(preferred_box="enorme"),
        _new_item(boxable=False),  # preferred_box sin boxable
        _new_item(fill_levels={"bajo": 5, "medio": 5, "alto": 9}, bulk=True, container="x"),
        _new_item(fill_levels={"bajo": 1, "medio": 2, "alto": 3, "extra": 4}, bulk=True),
        _new_item(campo_desconocido=1),
        _new_item(basis={"parts": [], "note": "x", "otro": 1}),
    ],
)
def test_invalid_new_fields_stop_startup(tmp_path, item):
    with pytest.raises(CatalogLoadError):
        JsonCatalogRepository(write(tmp_path, _with(item)))


def test_content_hash_is_exposed_by_the_loaded_catalog(tmp_path):
    cat = JsonCatalogRepository(write(tmp_path, valid())).get_catalog()
    assert len(cat.content_hash) == 64
