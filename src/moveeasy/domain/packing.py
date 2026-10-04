"""Modelo de dominio de la spec 02: reglas de embalaje, inventario y plan (§4)."""

import hashlib
import json
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from decimal import Decimal
from enum import Enum
from types import MappingProxyType
from typing import Any

from moveeasy.domain.constants import (
    CATALOG_KEY_PATTERN,
    FILL_FACTOR_MAX,
    FILL_FACTOR_MIN,
    MAX_ITEMS,
    MAX_LABEL_LENGTH,
    MAX_QUANTITY,
    MIN_LABEL_LENGTH,
    MIN_QUANTITY,
    OTHER_KEY,
    SAFETY_MARGIN_MAX,
    SAFETY_MARGIN_MIN,
    SEMVER_PATTERN,
)
from moveeasy.domain.enums import (
    BoxSize,
    ContentKind,
    ContentLevel,
    ItemCategory,
    Material,
    MaterialUnit,
    PackingWarning,
    RoomType,
)
from moveeasy.domain.exceptions import InvalidInventoryError, InvalidPackingRulesError
from moveeasy.domain.value_objects import Volume

# Unidad en la que se expresa cada material (§5.4).
MATERIAL_UNITS: Mapping[Material, MaterialUnit] = MappingProxyType(
    {
        Material.CINTA_ADHESIVA: MaterialUnit.ROLLO,
        Material.ROTULADOR: MaterialUnit.UNIDAD,
        Material.ETIQUETA: MaterialUnit.UNIDAD,
        Material.PLASTICO_BURBUJA: MaterialUnit.ROLLO,
        Material.PAPEL_EMBALAR: MaterialUnit.KG,
        Material.FILM_ESTIRABLE: MaterialUnit.ROLLO,
        Material.MANTA_PROTECCION: MaterialUnit.UNIDAD,
        Material.CANTONERA: MaterialUnit.UNIDAD,
    }
)


def _is_finite(value: object) -> bool:
    return isinstance(value, Decimal) and value.is_finite()


def _read_only(mapping: Mapping[Any, Any]) -> Mapping[Any, Any]:
    """Copia de solo lectura: el llamante no puede alterar la entidad mutando su dict."""
    return MappingProxyType(dict(mapping))


def _set(obj: object, name: str, value: object) -> None:
    object.__setattr__(obj, name, value)  # único modo de normalizar campos en un frozen


# --- Value objects ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BoxSpec:
    size: BoxSize
    volume_m3: Decimal

    def __post_init__(self) -> None:
        if not _is_finite(self.volume_m3) or self.volume_m3 <= 0:
            raise InvalidPackingRulesError(f"volumen de caja no positivo: {self.size}")


@dataclass(frozen=True)
class ContentRule:
    kind: ContentKind
    volume_m3: Decimal

    def __post_init__(self) -> None:
        if not _is_finite(self.volume_m3) or self.volume_m3 < 0:
            raise InvalidPackingRulesError(f"volumen de contenido inválido: {self.kind}")


@dataclass(frozen=True)
class KindPacking:
    box_size: BoxSize
    fragile: bool


@dataclass(frozen=True)
class MaterialLine:
    material: Material
    quantity: int
    unit: MaterialUnit

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise ValueError(f"cantidad de material no positiva: {self.material}")


@dataclass(frozen=True)
class InventoryItem:
    catalog_key: str
    name: str
    quantity: int
    unit_volume: Volume
    category: ItemCategory
    fragile: bool
    is_estimated: bool
    # Spec 06: los objetos `boxable` van en cajas; el resto son mobiliario (spec 02)
    boxable: bool = False
    preferred_box: BoxSize | None = None

    def __post_init__(self) -> None:
        valid = isinstance(self.quantity, int) and not isinstance(self.quantity, bool)
        if not valid or not MIN_QUANTITY <= self.quantity <= MAX_QUANTITY:
            raise InvalidInventoryError(
                f"cantidad fuera de [{MIN_QUANTITY}, {MAX_QUANTITY}]: {self.quantity!r}"
            )

    @property
    def total_volume(self) -> Volume:
        return self.unit_volume * self.quantity


@dataclass(frozen=True)
class RoomInventory:
    label: str
    room_type: RoomType
    items: tuple[InventoryItem, ...]

    def __post_init__(self) -> None:
        label = self.label.strip()
        if not MIN_LABEL_LENGTH <= len(label) <= MAX_LABEL_LENGTH:
            raise InvalidInventoryError("etiqueta de habitación con longitud inválida")
        if any(unicodedata.category(ch) == "Cc" for ch in label):
            raise InvalidInventoryError("etiqueta de habitación con caracteres de control")
        items = tuple(self.items)
        if len(items) > MAX_ITEMS:
            raise InvalidInventoryError(f"más de {MAX_ITEMS} objetos en la habitación")
        keys = [i.catalog_key for i in items if i.catalog_key != OTHER_KEY]
        if len(keys) != len(set(keys)):
            raise InvalidInventoryError("catalog_key repetida en la habitación")
        _set(self, "label", label)
        _set(self, "items", items)


# --- Reglas de embalaje -------------------------------------------------------------------------


@dataclass(frozen=True)
class MaterialRules:
    """Coeficientes de §5.4. Todos > 0."""

    cinta_boxes_per_roll: Decimal  # RN-13: 1 rollo cada N cajas a comprar
    rotulador_boxes_per_unit: Decimal  # RN-14: 1 rotulador cada N cajas a comprar
    etiquetas_per_box: Decimal  # RN-15: por caja a comprar
    burbuja_units_per_roll: Decimal  # RN-16: 1 rollo cada N (cajas frágiles + objetos frágiles)
    papel_kg_per_fragile_box: Decimal  # RN-17
    film_furniture_units_per_roll: Decimal  # RN-18: 1 rollo cada N unidades de mueble
    manta_min_unit_volume_m3: Decimal  # RN-19: volumen unitario mínimo para llevar manta
    mantas_per_item: Decimal  # RN-19
    cantoneras_per_fragile_item: Decimal  # RN-20

    def __post_init__(self) -> None:
        for f in fields(self):
            value = getattr(self, f.name)
            if not _is_finite(value) or value <= 0:
                raise InvalidPackingRulesError(f"coeficiente de material inválido: {f.name}")


@dataclass(frozen=True)
class PackingRules:
    version: str
    boxes: Mapping[BoxSize, BoxSpec]
    fill_factor: Decimal
    safety_margin: Decimal
    level_multipliers: Mapping[ContentLevel, Decimal]
    kind_packing: Mapping[ContentKind, KindPacking]
    item_contents: Mapping[str, tuple[ContentRule, ...]]
    room_base_contents: Mapping[RoomType, tuple[ContentRule, ...]]
    material_rules: MaterialRules
    # Spec 06 RN-19: qué tipo de contenido estimado sustituyen los objetos reales de cada categoría
    # (sin entrada = no sustituyen nada)
    category_content_kinds: Mapping[ItemCategory, ContentKind] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not SEMVER_PATTERN.fullmatch(self.version):
            raise InvalidPackingRulesError(f"versión no semver: {self.version!r}")
        if not _is_finite(self.fill_factor) or not (
            FILL_FACTOR_MIN <= self.fill_factor <= FILL_FACTOR_MAX
        ):
            raise InvalidPackingRulesError("fill_factor fuera de [0,50, 1,00]")
        if not _is_finite(self.safety_margin) or not (
            SAFETY_MARGIN_MIN <= self.safety_margin <= SAFETY_MARGIN_MAX
        ):
            raise InvalidPackingRulesError("safety_margin fuera de [0,00, 0,50]")

        self._require_complete("boxes", self.boxes, BoxSize)
        if any(spec.size is not size for size, spec in self.boxes.items()):
            raise InvalidPackingRulesError("la clave de `boxes` no coincide con su BoxSpec")
        self._require_complete("level_multipliers", self.level_multipliers, ContentLevel)
        if any(not _is_finite(m) or m <= 0 for m in self.level_multipliers.values()):
            raise InvalidPackingRulesError("multiplicador de nivel no positivo")
        self._require_complete("kind_packing", self.kind_packing, ContentKind)
        self._require_complete("room_base_contents", self.room_base_contents, RoomType)

        for key in self.item_contents:
            if not CATALOG_KEY_PATTERN.fullmatch(key):
                raise InvalidPackingRulesError(f"clave de item_contents inválida: {key!r}")

        if any(
            not isinstance(c, ItemCategory) or not isinstance(k, ContentKind)
            for c, k in self.category_content_kinds.items()
        ):
            raise InvalidPackingRulesError("category_content_kinds: categoría o tipo inválidos")
        _set(self, "category_content_kinds", _read_only(self.category_content_kinds))
        _set(self, "boxes", _read_only(self.boxes))
        _set(self, "level_multipliers", _read_only(self.level_multipliers))
        _set(self, "kind_packing", _read_only(self.kind_packing))
        _set(
            self, "item_contents", _read_only({k: tuple(v) for k, v in self.item_contents.items()})
        )
        _set(
            self,
            "room_base_contents",
            _read_only({k: tuple(v) for k, v in self.room_base_contents.items()}),
        )

    @property
    def content_hash(self) -> str:
        """SHA-256 del contenido (no de su formato ni de la versión): alimenta el guardarraíl que
        exige subir el semver cuando cambia cualquier coeficiente o regla."""

        def num(value: Decimal) -> str:
            return format(value.normalize(), "f")

        def contents(rules: tuple[ContentRule, ...]) -> list[list[str]]:
            return [[r.kind.value, num(r.volume_m3)] for r in rules]

        canonical = {
            "boxes": {k.value: num(v.volume_m3) for k, v in self.boxes.items()},
            "fill_factor": num(self.fill_factor),
            "safety_margin": num(self.safety_margin),
            "level_multipliers": {k.value: num(v) for k, v in self.level_multipliers.items()},
            "kind_packing": {
                k.value: [v.box_size.value, v.fragile] for k, v in self.kind_packing.items()
            },
            "item_contents": {k: contents(v) for k, v in self.item_contents.items()},
            "room_base_contents": {
                k.value: contents(v) for k, v in self.room_base_contents.items()
            },
            "materials": {
                f.name: num(getattr(self.material_rules, f.name))
                for f in fields(self.material_rules)
            },
            "category_content_kinds": {
                k.value: v.value for k, v in self.category_content_kinds.items()
            },
        }
        payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(payload.encode("ascii")).hexdigest()

    @staticmethod
    def _require_complete(name: str, mapping: Mapping[Any, Any], enum: type[Enum]) -> None:
        if set(mapping) != set(enum):
            raise InvalidPackingRulesError(
                f"`{name}` debe contener exactamente todos los {enum.__name__}"
            )


# --- Resultado ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class RoomPacking:
    label: str
    room_type: RoomType
    boxes: Mapping[BoxSize, int]
    fragile_boxes: int
    content_volume: Volume
    furniture_volume: Volume

    def __post_init__(self) -> None:
        if set(self.boxes) != set(BoxSize) or any(n < 0 for n in self.boxes.values()):
            raise ValueError("`boxes` debe tener los tres tamaños con cantidades >= 0")
        if not 0 <= self.fragile_boxes <= sum(self.boxes.values()):
            raise ValueError("`fragile_boxes` fuera de rango")
        _set(self, "boxes", _read_only(self.boxes))


@dataclass(frozen=True)
class PackingPlan:
    rooms: tuple[RoomPacking, ...]
    boxes_to_buy: Mapping[BoxSize, int]
    fragile_boxes: int
    materials: tuple[MaterialLine, ...]
    furniture_volume: Volume
    boxed_volume: Volume
    total_volume: Volume
    content_level: ContentLevel
    rules_version: str
    catalog_version: str
    warnings: frozenset[PackingWarning]

    def __post_init__(self) -> None:
        if set(self.boxes_to_buy) != set(BoxSize):
            raise ValueError("`boxes_to_buy` debe tener los tres tamaños")
        _set(self, "rooms", tuple(self.rooms))
        _set(self, "boxes_to_buy", _read_only(self.boxes_to_buy))
        _set(self, "materials", tuple(self.materials))
        _set(self, "warnings", frozenset(self.warnings))
