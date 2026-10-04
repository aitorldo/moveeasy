from pydantic import BaseModel

from moveeasy.application.list_catalog import CatalogListing
from moveeasy.domain.catalog import CatalogItem


class CatalogItemResponse(BaseModel):
    key: str
    name: str
    category: str
    unit: str
    volume_m3: str  # decimal como string (convención de la API)
    fragile_default: bool
    boxable: bool
    preferred_box: str | None
    aliases: list[str]
    bulk: bool
    container: str | None
    fill_levels: dict[str, int] | None

    @classmethod
    def from_item(cls, item: CatalogItem) -> "CatalogItemResponse":
        return cls(
            key=item.key,
            name=item.name,
            category=item.category.value,
            unit=item.unit,
            volume_m3=format(item.volume_m3.normalize(), "f"),
            fragile_default=item.fragile,
            boxable=item.boxable,
            preferred_box=item.preferred_box.value if item.preferred_box else None,
            aliases=list(item.aliases),
            bulk=item.bulk,
            container=item.container,
            fill_levels=(
                {level.value: n for level, n in item.fill_levels.items()}
                if item.fill_levels
                else None
            ),
        )


class CatalogResponse(BaseModel):
    catalog_version: str  # semver
    content_hash: str  # SHA-256 del catálogo completo
    items: list[CatalogItemResponse]

    @classmethod
    def from_listing(cls, listing: CatalogListing) -> "CatalogResponse":
        return cls(
            catalog_version=listing.catalog_version,
            content_hash=listing.content_hash,
            items=[CatalogItemResponse.from_item(i) for i in listing.items],
        )
