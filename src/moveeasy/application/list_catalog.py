from dataclasses import dataclass

from moveeasy.application.ports import CatalogRepository
from moveeasy.domain.catalog import CatalogItem


@dataclass(frozen=True)
class CatalogListing:
    catalog_version: str  # semver
    content_hash: str  # del catálogo completo, aunque la lista esté filtrada
    items: tuple[CatalogItem, ...]


class ListCatalog:
    """Spec 06 §7: `GET /catalog`. El catálogo vive en memoria, así que es síncrono."""

    def __init__(self, catalog_repository: CatalogRepository) -> None:
        self._catalog_repository = catalog_repository

    def execute(self, query: str | None = None) -> CatalogListing:
        catalog = self._catalog_repository.get_catalog()
        return CatalogListing(
            catalog_version=catalog.version,
            content_hash=catalog.content_hash,
            items=tuple(catalog.search(query)),
        )
