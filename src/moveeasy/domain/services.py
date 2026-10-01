import math
from decimal import Decimal

from moveeasy.domain.analysis import DetectedItem, RawDetection, RoomAnalysis
from moveeasy.domain.catalog import Catalog
from moveeasy.domain.constants import (
    ESTIMATED_MAX_M3,
    ESTIMATED_MIN_M3,
    MAX_ITEMS,
    MAX_QUANTITY,
    MIN_CONFIDENCE,
    OTHER_KEY,
    UNUSUAL_VOLUME_M3,
)
from moveeasy.domain.enums import AnalysisWarning as W
from moveeasy.domain.enums import RoomType
from moveeasy.domain.value_objects import Confidence, Volume


class RoomAnalysisBuilder:
    """Aplica RN-01..RN-12 en el orden de la spec 01 §4.5."""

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
                items[idx] = self._merge(items[idx], item, warnings)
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
        )

    @staticmethod
    def _valid_estimate(value: float | None) -> Decimal | None:
        if value is None or not math.isfinite(value):
            return None
        volume = Decimal(str(value))
        return volume if ESTIMATED_MIN_M3 <= volume <= ESTIMATED_MAX_M3 else None

    @staticmethod
    def _merge(a: DetectedItem, b: DetectedItem, warnings: set[W]) -> DetectedItem:
        quantity = a.quantity + b.quantity  # RN-07 + RN-03 sobre la suma
        if quantity > MAX_QUANTITY:
            quantity = MAX_QUANTITY
            warnings.add(W.QUANTITY_CLAMPED)
        confidence = Confidence(min(a.confidence.value, b.confidence.value))
        return DetectedItem(
            catalog_key=a.catalog_key,
            name=a.name,
            quantity=quantity,
            unit_volume=a.unit_volume,
            confidence=confidence,
            confidence_level=confidence.level,
            is_estimated=a.is_estimated,
            fragile=a.fragile,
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
