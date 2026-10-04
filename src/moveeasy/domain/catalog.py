import hashlib
import json
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType

from moveeasy.domain.constants import (
    CATALOG_KEY_PATTERN,
    MAX_ALIAS_LENGTH,
    MAX_BULK_QUANTITY,
    MAX_UNIT_LENGTH,
    OTHER_KEY,
    SEMVER_PATTERN,
)
from moveeasy.domain.enums import BoxSize, FillLevel, ItemCategory
from moveeasy.domain.exceptions import InvalidCatalogError

DEFAULT_UNIT = "pieza"


def normalize_search_text(text: str) -> str:
    """Minúsculas, sin tildes y con espacios simples: lo que se compara al buscar y al emparejar."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(stripped.split())


def _has_control_chars(text: str) -> bool:
    return any(unicodedata.category(ch) == "Cc" for ch in text)


@dataclass(frozen=True)
class CatalogItem:
    key: str
    name: str
    volume_m3: Decimal
    category: ItemCategory
    fragile: bool  # `fragile_default` en la API (spec 06 §6)
    # --- Spec 06 §6: todos opcionales, así las entradas de la spec 01 no cambian ---
    unit: str = DEFAULT_UNIT  # qué cuenta `quantity`: pieza, libro, fardo...
    boxable: bool = False
    preferred_box: BoxSize | None = None
    aliases: tuple[str, ...] = ()
    bulk: bool = False  # cantidad aproximada, hasta MAX_BULK_QUANTITY
    container: str | None = None  # qué cuenta el modelo en las entradas con `fill_levels`
    fill_levels: Mapping[FillLevel, int] | None = None  # unidades por contenedor y franja

    def __post_init__(self) -> None:
        if not 1 <= len(self.unit) <= MAX_UNIT_LENGTH or _has_control_chars(self.unit):
            raise InvalidCatalogError(f"unit inválida en {self.key!r}")
        for alias in self.aliases:
            if (
                not 1 <= len(alias.strip()) <= MAX_ALIAS_LENGTH
                or _has_control_chars(alias)
                or not normalize_search_text(alias)
            ):
                raise InvalidCatalogError(f"alias inválido en {self.key!r}")
        if self.preferred_box is not None and not self.boxable:
            raise InvalidCatalogError(f"preferred_box sin boxable en {self.key!r}")
        object.__setattr__(self, "aliases", tuple(self.aliases))
        if self.fill_levels is not None:
            self._validate_fill_levels(self.fill_levels)
            object.__setattr__(self, "fill_levels", MappingProxyType(dict(self.fill_levels)))
        elif self.container is not None:
            raise InvalidCatalogError(f"container sin fill_levels en {self.key!r}")

    def _validate_fill_levels(self, levels: Mapping[FillLevel, int]) -> None:
        if not self.bulk:
            raise InvalidCatalogError(f"fill_levels exige bulk en {self.key!r}")
        if not self.container or _has_control_chars(self.container):
            raise InvalidCatalogError(f"fill_levels exige container en {self.key!r}")
        if set(levels) != set(FillLevel):
            raise InvalidCatalogError(f"fill_levels debe tener bajo, medio y alto: {self.key!r}")
        values = [levels[FillLevel.BAJO], levels[FillLevel.MEDIO], levels[FillLevel.ALTO]]
        integers = all(isinstance(v, int) and not isinstance(v, bool) for v in values)
        if not integers or not 1 <= values[0] < values[1] < values[2] <= MAX_BULK_QUANTITY:
            raise InvalidCatalogError(
                f"fill_levels debe ser bajo < medio < alto, enteros en [1, {MAX_BULK_QUANTITY}]: "
                f"{self.key!r}"
            )

    def search_text(self) -> str:
        """Texto normalizado en el que busca `Catalog.search`."""
        parts = [self.key.replace("_", " "), self.name, *self.aliases]
        return " | ".join(normalize_search_text(p) for p in parts)

    def _canonical(self) -> dict[str, object]:
        return {
            "key": self.key,
            "name": self.name,
            "volume_m3": format(self.volume_m3.normalize(), "f"),
            "category": self.category.value,
            "fragile": self.fragile,
            "unit": self.unit,
            "boxable": self.boxable,
            "preferred_box": self.preferred_box.value if self.preferred_box else None,
            "aliases": list(self.aliases),
            "bulk": self.bulk,
            "container": self.container,
            "fill_levels": (
                {level.value: n for level, n in self.fill_levels.items()}
                if self.fill_levels
                else None
            ),
        }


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
        self._require_unique_aliases(indexed)
        self.version = version
        self._items = indexed

    @staticmethod
    def _require_unique_aliases(indexed: dict[str, CatalogItem]) -> None:
        """Un alias no puede coincidir (sin mayúsculas ni tildes) con la clave, el nombre ni los
        alias de OTRA entrada: así emparejar y buscar por alias no es ambiguo."""
        owners: dict[str, str] = {}
        for it in indexed.values():
            for term in (it.key.replace("_", " "), it.name):
                owners.setdefault(normalize_search_text(term), it.key)
        for it in indexed.values():
            for alias in it.aliases:
                term = normalize_search_text(alias)
                owner = owners.setdefault(term, it.key)
                if owner != it.key:
                    raise InvalidCatalogError(f"alias repetido: {alias!r} en {it.key!r}")

    @property
    def keys(self) -> list[str]:
        return list(self._items)

    @property
    def items(self) -> tuple[CatalogItem, ...]:
        return tuple(self._items.values())

    @property
    def content_hash(self) -> str:
        """SHA-256 del contenido funcional (no de su formato): ni la versión, ni el orden de las
        entradas, ni cómo se escriba un decimal lo alteran. Alimenta el ETag y el test de semver."""
        canonical = [self._items[k]._canonical() for k in sorted(self._items)]
        payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(payload.encode("ascii")).hexdigest()

    def search(self, query: str | None) -> list[CatalogItem]:
        """Entradas cuyo nombre, clave o alias contienen TODAS las palabras de `query` (sin
        mayúsculas ni tildes). Texto plano: nunca se interpreta como patrón. Orden del catálogo."""
        words = normalize_search_text((query or "").replace("_", " ")).split()
        if not words:
            return list(self._items.values())
        return [it for it in self._items.values() if all(w in it.search_text() for w in words)]

    def __contains__(self, key: object) -> bool:
        return key in self._items

    def get(self, key: str) -> CatalogItem:
        return self._items[key]
