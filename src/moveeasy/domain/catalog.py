from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from moveeasy.domain.constants import CATALOG_KEY_PATTERN, OTHER_KEY, SEMVER_PATTERN
from moveeasy.domain.enums import ItemCategory
from moveeasy.domain.exceptions import InvalidCatalogError


@dataclass(frozen=True)
class CatalogItem:
    key: str
    name: str
    volume_m3: Decimal
    category: ItemCategory
    fragile: bool


class Catalog:
    def __init__(self, version: str, items: Iterable[CatalogItem]) -> None:
        if not SEMVER_PATTERN.fullmatch(version):
            raise InvalidCatalogError(f"versión no semver: {version!r}")
        indexed: dict[str, CatalogItem] = {}
        for it in items:
            if not CATALOG_KEY_PATTERN.fullmatch(it.key):
                raise InvalidCatalogError(f"clave con formato inválido: {it.key!r}")
            if it.key in indexed:
                raise InvalidCatalogError(f"clave duplicada: {it.key!r}")
            if not it.volume_m3.is_finite() or it.volume_m3 <= 0:
                raise InvalidCatalogError(f"volumen no positivo en {it.key!r}")
            indexed[it.key] = it
        if OTHER_KEY not in indexed:
            raise InvalidCatalogError(f"falta la clave obligatoria {OTHER_KEY!r}")
        self.version = version
        self._items = indexed

    @property
    def keys(self) -> list[str]:
        return list(self._items)

    def __contains__(self, key: object) -> bool:
        return key in self._items

    def get(self, key: str) -> CatalogItem:
        return self._items[key]
