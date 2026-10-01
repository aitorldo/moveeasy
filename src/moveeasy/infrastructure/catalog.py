import json
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from moveeasy.application.ports import CatalogRepository
from moveeasy.domain.catalog import Catalog, CatalogItem
from moveeasy.domain.enums import ItemCategory
from moveeasy.domain.exceptions import InvalidCatalogError

# src/moveeasy/infrastructure/catalog.py -> raíz del repo (/app en la imagen Docker)
DEFAULT_CATALOG_PATH = Path(__file__).resolve().parents[3] / "data" / "volume_catalog.json"


class CatalogLoadError(Exception):
    """El catálogo no se pudo cargar o es inválido: la aplicación no debe arrancar."""


class _ItemModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=False)

    key: str
    name: str
    volume_m3: Decimal
    category: ItemCategory
    fragile: bool


class _CatalogFileModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    items: list[_ItemModel]


class JsonCatalogRepository(CatalogRepository):
    """Carga y valida el catálogo una sola vez (en el constructor) y lo sirve desde memoria."""

    def __init__(self, path: Path = DEFAULT_CATALOG_PATH) -> None:
        self._catalog = self._load(Path(path))

    def get_catalog(self) -> Catalog:
        return self._catalog

    @staticmethod
    def _load(path: Path) -> Catalog:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            parsed = _CatalogFileModel.model_validate(raw)
            return Catalog(
                version=parsed.version,
                items=[
                    CatalogItem(i.key, i.name, i.volume_m3, i.category, i.fragile)
                    for i in parsed.items
                ],
            )
        except (OSError, ValueError, ValidationError, InvalidCatalogError) as exc:
            raise CatalogLoadError(f"Catálogo inválido o ilegible: {path.name}") from exc
