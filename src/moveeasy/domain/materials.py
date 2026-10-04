"""Materiales de embalaje (spec 02 §5.4) y redondeos hacia arriba, compartidos por el plan."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

from moveeasy.domain.enums import BoxSize, ItemCategory, Material
from moveeasy.domain.packing import MATERIAL_UNITS, MaterialLine, PackingRules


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
