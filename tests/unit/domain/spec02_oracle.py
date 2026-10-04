"""ORÁCULO de la spec 02 v1.0.0: el algoritmo original de `PackingCalculator` (commit e3587c8).

Se conserva SOLO en los tests. Demuestra que el cálculo unificado de la spec 06 da las mismas
cifras con entradas de la spec 02 (ningún caso con solo contenido estimado da menos cajas).
"""

from collections.abc import Sequence
from decimal import ROUND_CEILING, Decimal

from moveeasy.domain.constants import MAX_ROOMS, MIN_ROOMS
from moveeasy.domain.enums import (
    BoxSize,
    ContentKind,
    ContentLevel,
    ItemCategory,
    Material,
    PackingWarning,
)
from moveeasy.domain.exceptions import InvalidInventoryError
from moveeasy.domain.packing import (
    MATERIAL_UNITS,
    MaterialLine,
    PackingPlan,
    PackingRules,
    RoomInventory,
    RoomPacking,
)
from moveeasy.domain.value_objects import Volume


def _ceil(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def _ceil_div(numerator: Decimal, denominator: Decimal) -> int:
    """⌈a / b⌉ exacto: `divmod` de Decimal no depende de la precisión del contexto."""
    quotient, remainder = divmod(numerator, denominator)
    return int(quotient) + (1 if remainder else 0)


class Spec02Oracle:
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
            count = Spec02Oracle._boxes_needed(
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
        m = rules.material_rules
        items = [item for room in rooms for item in room.items]
        boxes_to_buy = Decimal(sum(to_buy.values()))
        fragile_units = Decimal(sum(i.quantity for i in items if i.fragile))
        furniture_units = Decimal(
            sum(i.quantity for i in items if i.category is ItemCategory.MUEBLE)
        )
        blanket_units = Decimal(
            sum(
                i.quantity
                for i in items
                if i.category in (ItemCategory.MUEBLE, ItemCategory.ELECTRODOMESTICO)
                and i.unit_volume.value >= m.manta_min_unit_volume_m3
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
