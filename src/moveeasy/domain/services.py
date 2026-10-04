import math
import unicodedata
from collections.abc import Sequence
from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal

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
    ContentLevel,
    ItemCategory,
    RoomType,
    VolumeSource,
)
from moveeasy.domain.exceptions import InvalidInventoryError
from moveeasy.domain.inventory import Dimensions
from moveeasy.domain.packing import PackingPlan, PackingRules, RoomInventory, RoomPacking
from moveeasy.domain.plan_calculator import PlanCalculator, PlanItem, PlanRoom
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


class PackingCalculator:
    """Cálculo de cajas y materiales de la spec 02, sobre el CÁLCULO ÚNICO de dominio
    (`PlanCalculator`, spec 06 RN-19): el plan detallado y `/packing/estimate` salen del mismo.

    Con objetos de la spec 01 (ninguno `boxable`) las cifras son las de la spec 02 v1.0.0; con
    objetos `boxable` se reparten además con first-fit decreasing y descuentan su volumen del
    contenido estimado.
    """

    def __init__(self, max_boxes: int | None = None) -> None:
        # None = sin tope (como la spec 02); la API pasa `MAX_PLAN_BOXES` para acotar el trabajo
        self._max_boxes = max_boxes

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
        plan_rooms = [
            PlanRoom(
                f"r{n}",
                room.label,
                room.room_type,
                tuple(
                    PlanItem(
                        item_id=f"r{n}-i{m}",
                        catalog_key=item.catalog_key,
                        name=item.name,
                        quantity=item.quantity,
                        unit_volume=item.unit_volume.value,
                        category=item.category,
                        fragile=item.fragile,
                        boxable=item.boxable,
                        is_estimated=item.is_estimated,
                        preferred_box=item.preferred_box,
                    )
                    for m, item in enumerate(room.items)
                ),
            )
            for n, room in enumerate(rooms)
        ]
        detailed = PlanCalculator().calculate(
            plan_rooms, content_level, rules, catalog_version, max_boxes=self._max_boxes
        )
        return PackingPlan(
            rooms=tuple(
                RoomPacking(
                    label=r.label,
                    room_type=r.room_type,
                    boxes=r.boxes_by_size,
                    fragile_boxes=r.fragile_boxes,
                    content_volume=Volume(r.content_volume),
                    furniture_volume=Volume(r.furniture_volume),
                )
                for r in detailed.rooms
            ),
            boxes_to_buy=detailed.boxes_to_buy,
            fragile_boxes=detailed.fragile_boxes,
            materials=detailed.materials,
            furniture_volume=Volume(detailed.furniture_volume),
            boxed_volume=Volume(detailed.boxed_volume),
            total_volume=Volume(detailed.total_volume),
            content_level=content_level,
            rules_version=detailed.rules_version,
            catalog_version=catalog_version,
            warnings=detailed.warnings,
        )
