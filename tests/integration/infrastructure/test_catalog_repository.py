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
    assert catalog.version == "1.0.0"
    assert len(catalog.keys) == 32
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
