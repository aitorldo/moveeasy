import math
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from moveeasy.domain.analysis import DetectedItem, RawDetection, RoomAnalysis
from moveeasy.domain.catalog import Catalog
from moveeasy.domain.constants import (
    ESTIMATED_MAX_M3,
    ESTIMATED_MIN_M3,
    MAX_ITEMS,
    MAX_QUANTITY,
    MAX_ROOMS,
    MIN_CONFIDENCE,
    MIN_ROOMS,
    OTHER_KEY,
    UNUSUAL_VOLUME_M3,
)
from moveeasy.domain.enums import AnalysisWarning as W
from moveeasy.domain.enums import (
    BoxSize,
    ContentKind,
    ContentLevel,
    ItemCategory,
    Material,
    PackingWarning,
    RoomType,
    VolumeSource,
)
from moveeasy.domain.exceptions import InvalidInventoryError
from moveeasy.domain.inventory import Dimensions
from moveeasy.domain.packing import (
    MATERIAL_UNITS,
    MaterialLine,
    PackingPlan,
    PackingRules,
    RoomInventory,
    RoomPacking,
)
from moveeasy.domain.value_objects import Confidence, Volume
from moveeasy.domain.volume import (
    VolumePolicy,
    cap_quantity_by_volume,
    max_quantity_for,
    resolve_quantity,
    volume_from_dimensions,
)

MAX_LABEL_CHARS = 80
_VOLUME_PLACES = Decimal("0.000001")


def clean_label(text: str | None) -> str | None:
    """Etiqueta del modelo como TEXTO inerte: sin caracteres de control, espacios simples, 80
    caracteres como máximo. No se interpreta ni se filtra su contenido (un `<script>` o un
    "ignora las instrucciones" son solo palabras): quien lo pinte debe escaparlo."""
    if not isinstance(text, str):
        return None
    kept = "".join(" " if unicodedata.category(c) == "Cc" else c for c in text)
    cleaned = " ".join(kept.split())[:MAX_LABEL_CHARS].strip()
    return cleaned or None


def _dimensions(raw: tuple[float, float, float] | None) -> Dimensions | None:
    """Dimensiones del modelo; si no son números válidos se ignoran (queda sin volumen)."""
    if raw is None:
        return None
    try:
        width, depth, height = (Decimal(str(v)) for v in raw)
        return Dimensions(width, depth, height)
    except (ArithmeticError, ValueError, TypeError):  # NaN, infinitos, ≤ 0 o > 10 m
        return None


class RoomAnalysisBuilder:
    """Aplica RN-01..RN-12 en el orden de la spec 01 §4.5 y, para las detecciones con `label`, las
    reglas de la spec 06 (RN-1..RN-5): volumen siempre calculado por el backend."""

    def __init__(self, policy: VolumePolicy | None = None) -> None:
        self._policy = policy or VolumePolicy()

    def build(
        self, room_type: RoomType, raw_detections: list[RawDetection], catalog: Catalog
    ) -> RoomAnalysis:
        warnings: set[W] = set()
        items: list[DetectedItem] = []
        merge_slot: dict[str, int] = {}

        for raw in raw_detections:
            item = self._normalize(raw, catalog, warnings)
            if item is None:
                continue
            if item.catalog_key == OTHER_KEY:  # RN-07: los "otro" no se fusionan
                items.append(item)
            elif item.catalog_key in merge_slot:
                idx = merge_slot[item.catalog_key]
                items[idx] = self._merge(items[idx], item, warnings, catalog, self._policy)
            else:
                merge_slot[item.catalog_key] = len(items)
                items.append(item)

        items = self._truncate(items, warnings)
        items.sort(key=lambda i: (-i.total_volume.value, i.catalog_key))  # RN-12 (orden estable)

        total = Volume(sum((i.total_volume.value for i in items), Decimal(0)))
        if not items:
            warnings.add(W.NO_ITEMS_DETECTED)
        if total.value > UNUSUAL_VOLUME_M3:
            warnings.add(W.UNUSUAL_VOLUME)
        return RoomAnalysis(room_type, items, total, catalog.version, warnings)

    def _normalize(
        self, raw: RawDetection, catalog: Catalog, warnings: set[W]
    ) -> DetectedItem | None:
        # La salida del modelo no es fiable: valores no válidos se descartan sin lanzar.
        if math.isnan(raw.confidence) or not 0.0 <= raw.confidence <= 1.0:
            return None
        if raw.confidence < MIN_CONFIDENCE:  # RN-04
            warnings.add(W.LOW_CONFIDENCE_DISCARDED)
            return None
        if raw.label is not None:  # formato de la spec 06
            return self._normalize_v2(raw, catalog, warnings)

        key = raw.catalog_key
        if key not in catalog:  # RN-05
            key = OTHER_KEY
            warnings.add(W.UNKNOWN_KEY_RECLASSIFIED)
        entry = catalog.get(key)

        estimated = key == OTHER_KEY
        if estimated:  # RN-06
            unit = self._valid_estimate(raw.estimated_volume_m3)
            if unit is None:
                warnings.add(W.ESTIMATED_ITEM_DISCARDED)
                return None
        else:  # RN-01: el volumen del modelo se ignora
            unit = entry.volume_m3

        if raw.quantity <= 0:  # RN-03
            return None
        quantity = raw.quantity
        if quantity > MAX_QUANTITY:
            quantity = MAX_QUANTITY
            warnings.add(W.QUANTITY_CLAMPED)

        confidence = Confidence(raw.confidence)
        return DetectedItem(
            catalog_key=key,
            name=entry.name,
            quantity=quantity,
            unit_volume=Volume(unit),
            confidence=confidence,
            confidence_level=confidence.level,
            is_estimated=estimated,
            fragile=entry.fragile,
            category=entry.category,
            needs_review=estimated,
            volume_source=VolumeSource.MODEL_ESTIMATE if estimated else VolumeSource.CATALOG,
            boxable=entry.boxable,
        )

    def _normalize_v2(
        self, raw: RawDetection, catalog: Catalog, warnings: set[W]
    ) -> DetectedItem | None:
        """Spec 06 RN-1..RN-5. Toda la entrada es dato no confiable: se recorta, se acota o se
        descarta, pero nunca rompe el análisis ni supera los límites."""
        policy = self._policy
        known = raw.catalog_key in catalog and raw.catalog_key != OTHER_KEY
        entry = catalog.get(raw.catalog_key) if known else None
        if entry is None and raw.catalog_key != OTHER_KEY and raw.catalog_key not in catalog:
            warnings.add(W.UNKNOWN_KEY_RECLASSIFIED)  # RN-4: pasa a "sin catalogar"
        resolved = resolve_quantity(entry, raw.quantity, raw.fill_level, policy)
        if resolved is None:  # cantidad ≤ 0
            return None
        if resolved.clamped:
            warnings.add(W.QUANTITY_CLAMPED)
        confidence = Confidence(raw.confidence)
        label = clean_label(raw.label)
        if entry is not None:  # RN-2: cantidad × volumen del catálogo, nunca el del modelo
            quantity = self._cap(resolved.value, entry.volume_m3, warnings)
            return DetectedItem(
                catalog_key=entry.key,
                name=entry.name,
                quantity=quantity,
                unit_volume=Volume(entry.volume_m3),
                confidence=confidence,
                confidence_level=confidence.level,
                is_estimated=False,
                fragile=entry.fragile if raw.fragile is None else raw.fragile,
                label=label or entry.name,
                category=entry.category,
                approximate=resolved.approximate,
                needs_review=False,
                volume_known=True,
                volume_source=VolumeSource.CATALOG,
                boxable=entry.boxable,
            )
        # Sin catalogar (RN-5): pendiente de revisión; volumen por dimensiones, acotado (RN-2)
        other = catalog.get(OTHER_KEY)
        dimensions = _dimensions(raw.dimensions_cm)
        unit, known_volume, quantity = Decimal(0), False, resolved.value
        if dimensions is None:
            warnings.add(W.UNCATALOGED_WITHOUT_VOLUME)
        else:
            estimate = volume_from_dimensions(dimensions, policy)
            if estimate.clamped:
                warnings.add(W.UNCATALOGED_VOLUME_CLAMPED)
            unit = estimate.value.quantize(_VOLUME_PLACES, rounding=ROUND_HALF_UP)
            known_volume = True
            quantity = self._cap(quantity, unit, warnings)
        return DetectedItem(
            catalog_key=OTHER_KEY,
            name=label or other.name,
            quantity=quantity,
            unit_volume=Volume(unit),
            confidence=confidence,
            confidence_level=confidence.level,
            is_estimated=True,
            fragile=bool(raw.fragile),
            label=label or other.name,
            category=raw.category or ItemCategory.OTRO,
            approximate=False,
            needs_review=True,
            volume_known=known_volume,
            volume_source=VolumeSource.MODEL_ESTIMATE,
            dimensions=dimensions,
            boxable=False,
        )

    def _cap(self, quantity: int, unit: Decimal, warnings: set[W]) -> int:
        """RN-12: tope del volumen total de una línea."""
        capped = cap_quantity_by_volume(quantity, unit, self._policy)
        if capped.clamped:
            warnings.add(W.QUANTITY_CLAMPED)
        return capped.value

    @staticmethod
    def _valid_estimate(value: float | None) -> Decimal | None:
        if value is None or not math.isfinite(value):
            return None
        volume = Decimal(str(value))
        return volume if ESTIMATED_MIN_M3 <= volume <= ESTIMATED_MAX_M3 else None

    @staticmethod
    def _merge(
        a: DetectedItem, b: DetectedItem, warnings: set[W], catalog: Catalog, policy: VolumePolicy
    ) -> DetectedItem:
        quantity = a.quantity + b.quantity  # RN-07 + RN-03 sobre la suma
        # Formato de la spec 06 (con etiqueta): 1000 para las entradas `bulk` y tope de volumen
        limit = (
            max_quantity_for(catalog.get(a.catalog_key)) if a.label is not None else MAX_QUANTITY
        )
        if quantity > limit:
            quantity = limit
            warnings.add(W.QUANTITY_CLAMPED)
        if a.label is not None:
            capped = cap_quantity_by_volume(quantity, a.unit_volume.value, policy)
            if capped.clamped:
                warnings.add(W.QUANTITY_CLAMPED)
            quantity = capped.value
        confidence = Confidence(min(a.confidence.value, b.confidence.value))
        return replace(
            a,
            quantity=quantity,
            confidence=confidence,
            confidence_level=confidence.level,
            fragile=a.fragile or b.fragile,
            approximate=a.approximate or b.approximate,
        )

    @staticmethod
    def _truncate(items: list[DetectedItem], warnings: set[W]) -> list[DetectedItem]:
        if len(items) <= MAX_ITEMS:
            return items
        warnings.add(W.TOO_MANY_ITEMS)  # RN-08
        ranked = sorted(
            range(len(items)),
            key=lambda n: (
                -items[n].confidence.value,
                -items[n].total_volume.value,
                items[n].catalog_key,
            ),
        )
        keep = set(ranked[:MAX_ITEMS])
        return [it for n, it in enumerate(items) if n in keep]


def _ceil(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def _ceil_div(numerator: Decimal, denominator: Decimal) -> int:
    """⌈a / b⌉ exacto: `divmod` de Decimal no depende de la precisión del contexto."""
    quotient, remainder = divmod(numerator, denominator)
    return int(quotient) + (1 if remainder else 0)


@dataclass(frozen=True)
class MaterialUnits:
    """Lo que necesitan los materiales de un objeto que NO va en caja (spec 02 §5.4)."""

    quantity: int
    fragile: bool
    category: ItemCategory
    unit_volume: Decimal


def compute_materials(
    units: Sequence[MaterialUnits],
    to_buy: Mapping[BoxSize, int],
    fragile_boxes: int,
    rules: PackingRules,
) -> tuple[MaterialLine, ...]:
    """Materiales de embalaje (RN-13..RN-20). Siempre hacia arriba; las líneas a 0 se omiten."""
    m = rules.material_rules
    boxes_to_buy = Decimal(sum(to_buy.values()))
    fragile_units = Decimal(sum(u.quantity for u in units if u.fragile))
    furniture_units = Decimal(sum(u.quantity for u in units if u.category is ItemCategory.MUEBLE))
    blanket_units = Decimal(
        sum(
            u.quantity
            for u in units
            if u.category in (ItemCategory.MUEBLE, ItemCategory.ELECTRODOMESTICO)
            and u.unit_volume >= m.manta_min_unit_volume_m3
        )
    )
    fragile = Decimal(fragile_boxes)

    quantities = {  # §5.4: siempre hacia arriba
        Material.CINTA_ADHESIVA: _ceil_div(boxes_to_buy, m.cinta_boxes_per_roll),
        Material.ROTULADOR: _ceil_div(boxes_to_buy, m.rotulador_boxes_per_unit),
        Material.ETIQUETA: _ceil(boxes_to_buy * m.etiquetas_per_box),
        Material.PLASTICO_BURBUJA: _ceil_div(fragile + fragile_units, m.burbuja_units_per_roll),
        Material.PAPEL_EMBALAR: _ceil(fragile * m.papel_kg_per_fragile_box),
        Material.FILM_ESTIRABLE: _ceil_div(furniture_units, m.film_furniture_units_per_roll),
        Material.MANTA_PROTECCION: _ceil(blanket_units * m.mantas_per_item),
        Material.CANTONERA: _ceil(fragile_units * m.cantoneras_per_fragile_item),
    }
    return tuple(  # orden del enum; sin líneas a 0 (CA-08)
        MaterialLine(material, quantities[material], MATERIAL_UNITS[material])
        for material in Material
        if quantities[material] > 0
    )


class PackingCalculator:
    """Aplica RN-01..RN-24 en el orden de la spec 02 §4.4. Todo en Decimal."""

    def calculate(
        self,
        rooms: Sequence[RoomInventory],
        content_level: ContentLevel,
        rules: PackingRules,
        catalog_version: str,
    ) -> PackingPlan:
        if not MIN_ROOMS <= len(rooms) <= MAX_ROOMS:
            raise InvalidInventoryError(
                f"el número de habitaciones debe estar en [{MIN_ROOMS}, {MAX_ROOMS}]"
            )

        multiplier = rules.level_multipliers[content_level]
        packings = [self._pack_room(room, multiplier, rules) for room in rooms]  # RN-01..RN-07

        # RN-08: margen sobre el total por tamaño, nunca por habitación
        to_buy = {
            size: self._with_margin(sum(p.boxes[size] for p in packings), rules.safety_margin)
            for size in BoxSize
        }
        fragile_boxes = sum(p.fragile_boxes for p in packings)

        furniture = Volume(sum((p.furniture_volume.value for p in packings), Decimal(0)))  # RN-09
        boxed = Volume(  # RN-10: cajas por habitación, sin margen
            sum(
                (n * rules.boxes[size].volume_m3 for p in packings for size, n in p.boxes.items()),
                Decimal(0),
            )
        )
        total = furniture + boxed  # RN-11

        materials = self._materials(rooms, to_buy, fragile_boxes, rules)
        warnings = self._warnings(rooms, packings, to_buy, furniture)
        return PackingPlan(
            rooms=tuple(packings),
            boxes_to_buy=to_buy,
            fragile_boxes=fragile_boxes,
            materials=materials,
            furniture_volume=furniture,
            boxed_volume=boxed,
            total_volume=total,
            content_level=content_level,
            rules_version=rules.version,  # RN-24
            catalog_version=catalog_version,
            warnings=warnings,
        )

    @staticmethod
    def _pack_room(room: RoomInventory, multiplier: Decimal, rules: PackingRules) -> RoomPacking:
        content: dict[ContentKind, Decimal] = {}
        for item in room.items:  # RN-01(a); RN-03: sin perfil no aporta nada
            for content_rule in rules.item_contents.get(item.catalog_key, ()):
                volume = content_rule.volume_m3 * item.quantity
                content[content_rule.kind] = content.get(content_rule.kind, Decimal(0)) + volume
        for content_rule in rules.room_base_contents[room.room_type]:  # RN-01(b)
            content[content_rule.kind] = (
                content.get(content_rule.kind, Decimal(0)) + content_rule.volume_m3
            )
        content = {kind: volume * multiplier for kind, volume in content.items()}  # RN-02

        groups: dict[tuple[BoxSize, bool], Decimal] = {}
        for kind, volume in content.items():  # RN-04
            packing = rules.kind_packing[kind]
            key = (packing.box_size, packing.fragile)
            groups[key] = groups.get(key, Decimal(0)) + volume

        boxes = {size: 0 for size in BoxSize}
        fragile_boxes = 0
        for (size, fragile), volume in groups.items():  # RN-05, RN-06
            count = PackingCalculator._boxes_needed(
                volume, rules.boxes[size].volume_m3, rules.fill_factor
            )
            boxes[size] += count
            if fragile:
                fragile_boxes += count

        return RoomPacking(
            label=room.label,
            room_type=room.room_type,
            boxes=boxes,
            fragile_boxes=fragile_boxes,
            content_volume=Volume(sum(content.values(), Decimal(0))),
            furniture_volume=Volume(sum((i.total_volume.value for i in room.items), Decimal(0))),
        )

    @staticmethod
    def _boxes_needed(volume: Decimal, box_volume: Decimal, fill_factor: Decimal) -> int:
        if volume <= 0:
            return 0
        return _ceil_div(volume, box_volume * fill_factor)  # RN-05

    @staticmethod
    def _with_margin(total: int, margin: Decimal) -> int:
        if total == 0:
            return 0
        return _ceil(Decimal(total) * (1 + margin))  # RN-08

    @staticmethod
    def _materials(
        rooms: Sequence[RoomInventory],
        to_buy: dict[BoxSize, int],
        fragile_boxes: int,
        rules: PackingRules,
    ) -> tuple[MaterialLine, ...]:
        units = [
            MaterialUnits(i.quantity, i.fragile, i.category, i.unit_volume.value)
            for room in rooms
            for i in room.items
        ]
        return compute_materials(units, to_buy, fragile_boxes, rules)

    @staticmethod
    def _warnings(
        rooms: Sequence[RoomInventory],
        packings: Sequence[RoomPacking],
        to_buy: dict[BoxSize, int],
        furniture: Volume,
    ) -> frozenset[PackingWarning]:
        warnings: set[PackingWarning] = set()
        if sum(to_buy.values()) == 0 and furniture.value == 0:  # RN-21
            warnings.add(PackingWarning.EMPTY_PLAN)
        if any(item.is_estimated for room in rooms for item in room.items):  # RN-22
            warnings.add(PackingWarning.ESTIMATED_ITEMS_INCLUDED)
        if any(sum(p.boxes.values()) == 0 for p in packings):  # RN-23
            warnings.add(PackingWarning.ROOM_WITHOUT_BOXES)
        return frozenset(warnings)
