import json
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, StrictInt, ValidationError

from moveeasy.application.ports import CatalogRepository
from moveeasy.domain.catalog import Catalog, CatalogItem
from moveeasy.domain.constants import CATALOG_VOLUME_MAX_M3, CATALOG_VOLUME_MIN_M3
from moveeasy.domain.enums import BoxSize, FillLevel, ItemCategory
from moveeasy.domain.exceptions import InvalidCatalogError

# src/moveeasy/infrastructure/catalog.py -> raíz del repo (/app en la imagen Docker)
DEFAULT_CATALOG_PATH = Path(__file__).resolve().parents[3] / "data" / "volume_catalog.json"


class CatalogLoadError(Exception):
    """El catálogo no se pudo cargar o es inválido: la aplicación no debe arrancar."""


class _BasisPartModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimensions_cm: list[float] = Field(min_length=3, max_length=3)
    multiplier: float = 1.0
    count: int = 1
    label: str | None = None


class _BasisModel(BaseModel):
    """Hipótesis del volumen (dimensiones × multiplicador). Es documentación: el dominio no la usa,
    pero un test recalcula el volumen con ella y el cargador comprueba su forma."""

    model_config = ConfigDict(extra="forbid")

    parts: list[_BasisPartModel] = Field(min_length=1)
    note: str
    tolerance: float | None = None


class _ItemModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=False)

    key: str
    name: str
    volume_m3: Decimal
    category: ItemCategory
    fragile: bool
    # Spec 06 §6: opcionales; las entradas de la spec 01 no los llevan
    unit: str = "pieza"
    boxable: bool = False
    preferred_box: BoxSize | None = None
    aliases: list[str] = Field(default_factory=list)
    bulk: bool = False
    container: str | None = None
    fill_levels: dict[FillLevel, StrictInt] | None = None
    basis: _BasisModel | None = None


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
            for i in parsed.items:  # CA-12: rango del volumen unitario, al arrancar
                if not CATALOG_VOLUME_MIN_M3 <= i.volume_m3 <= CATALOG_VOLUME_MAX_M3:
                    raise InvalidCatalogError(f"volumen fuera de rango en {i.key!r}")
            return Catalog(
                version=parsed.version,
                items=[
                    CatalogItem(
                        key=i.key,
                        name=i.name,
                        volume_m3=i.volume_m3,
                        category=i.category,
                        fragile=i.fragile,
                        unit=i.unit,
                        boxable=i.boxable,
                        preferred_box=i.preferred_box,
                        aliases=tuple(i.aliases),
                        bulk=i.bulk,
                        container=i.container,
                        fill_levels=i.fill_levels,
                    )
                    for i in parsed.items
                ],
            )
        except (OSError, ValueError, ValidationError, InvalidCatalogError) as exc:
            raise CatalogLoadError(f"Catálogo inválido o ilegible: {path.name}") from exc
