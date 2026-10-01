from decimal import Decimal

import pytest

from moveeasy.domain.catalog import Catalog
from moveeasy.domain.enums import ItemCategory
from moveeasy.domain.exceptions import InvalidCatalogError

from .conftest import item

OTRO = item("otro", "0.10", ItemCategory.OTRO)


def test_catalog_indexes_by_key_and_exposes_allowed_keys(catalog):
    assert catalog.version == "1.0.0"
    assert "silla" in catalog
    assert "jacuzzi" not in catalog
    assert catalog.get("silla").volume_m3 == Decimal("0.20")
    assert set(catalog.keys) == {"sofa_3_plazas", "silla", "mesa_comedor", "televisor", "otro"}


def test_ca14_rejects_duplicate_keys():
    with pytest.raises(InvalidCatalogError, match="duplicad"):
        Catalog("1.0.0", [item("silla", "0.2"), item("silla", "0.3"), OTRO])


@pytest.mark.parametrize(
    "key",
    ["Silla", "1silla", "s", "silla-roja", "silla roja", "sillón", "", "a" * 51, "_silla"],
)
def test_ca14_rejects_invalid_key_format(key):
    with pytest.raises(InvalidCatalogError, match="clave"):
        Catalog("1.0.0", [item(key, "0.2"), OTRO])


@pytest.mark.parametrize("key", ["ab", "a" * 50, "mesa_2_patas"])
def test_ca14_accepts_boundary_keys(key):
    assert key in Catalog("1.0.0", [item(key, "0.2"), OTRO])


@pytest.mark.parametrize("volume", ["0", "-0.5"])
def test_ca14_rejects_non_positive_volume(volume):
    with pytest.raises(InvalidCatalogError, match="volumen"):
        Catalog("1.0.0", [item("silla", volume), OTRO])


def test_ca14_rejects_catalog_without_otro():
    with pytest.raises(InvalidCatalogError, match="otro"):
        Catalog("1.0.0", [item("silla", "0.2")])


@pytest.mark.parametrize("version", ["1.0", "v1.0.0", "1.0.0.0", "", "uno"])
def test_catalog_requires_semver_version(version):
    with pytest.raises(InvalidCatalogError, match="versión"):
        Catalog(version, [OTRO])


def test_get_unknown_key_raises_keyerror(catalog):
    with pytest.raises(KeyError):
        catalog.get("jacuzzi")
