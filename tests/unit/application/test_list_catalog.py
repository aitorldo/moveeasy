"""Spec 06 §6/§7 (CA-12): caso de uso ListCatalog."""

from moveeasy.application.list_catalog import ListCatalog
from moveeasy.domain.catalog import Catalog
from moveeasy.domain.enums import ItemCategory
from tests.unit.domain.conftest import item


class _Repo:
    def __init__(self, catalog: Catalog) -> None:
        self._catalog = catalog

    def get_catalog(self) -> Catalog:
        return self._catalog


def _catalog() -> Catalog:
    return Catalog(
        "2.0.0",
        [
            item("silla", "0.2", name="Silla"),
            item("mesa", "0.8", name="Mesa de comedor"),
            item("otro", "0.1", ItemCategory.OTRO, name="Otro objeto"),
        ],
    )


def test_returns_version_hash_and_all_items_without_query():
    catalog = _catalog()
    listing = ListCatalog(_Repo(catalog)).execute(None)
    assert listing.catalog_version == "2.0.0"
    assert listing.content_hash == catalog.content_hash
    assert [i.key for i in listing.items] == ["silla", "mesa", "otro"]


def test_filters_by_query():
    listing = ListCatalog(_Repo(_catalog())).execute("COMEDOR")
    assert [i.key for i in listing.items] == ["mesa"]
    assert listing.content_hash == _catalog().content_hash  # el hash es del catálogo entero
