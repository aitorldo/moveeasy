"""Spec 06 RN-1, RN-2, RN-12: cantidades, franjas de llenado y volumen.

El volumen lo calcula el BACKEND; el modelo solo propone clase, cantidad aproximada o franja y,
sin catalogar, dimensiones.
"""

from dataclasses import dataclass
from decimal import Decimal

from moveeasy.domain.catalog import CatalogItem
from moveeasy.domain.constants import (
    CATALOG_VOLUME_MAX_M3,
    DEFAULT_MAX_OBJECT_VOLUME_M3,
    ESTIMATED_MAX_M3,
    ESTIMATED_MIN_M3,
    MAX_BULK_QUANTITY,
    MAX_QUANTITY,
)
from moveeasy.domain.enums import FillLevel
from moveeasy.domain.exceptions import InvalidInventoryError
from moveeasy.domain.inventory import Dimensions


@dataclass(frozen=True)
class VolumePolicy:
    """Parámetros configurables (Settings). Los valores de serie son los de la spec 01."""

    uncataloged_min_m3: Decimal = ESTIMATED_MIN_M3
    uncataloged_max_m3: Decimal = ESTIMATED_MAX_M3
    max_object_volume_m3: Decimal = DEFAULT_MAX_OBJECT_VOLUME_M3

    def __post_init__(self) -> None:
        values = (self.uncataloged_min_m3, self.uncataloged_max_m3, self.max_object_volume_m3)
        if not all(v.is_finite() for v in values):
            raise InvalidInventoryError("política de volumen no finita")
        if not 0 < self.uncataloged_min_m3 <= self.uncataloged_max_m3:
            raise InvalidInventoryError("rango de volumen sin catalogar inválido")
        if self.max_object_volume_m3 < CATALOG_VOLUME_MAX_M3:
            raise InvalidInventoryError(
                f"el tope por objeto no puede bajar de {CATALOG_VOLUME_MAX_M3} m³"
            )


@dataclass(frozen=True)
class ResolvedQuantity:
    value: int
    approximate: bool
    clamped: bool


@dataclass(frozen=True)
class EstimatedVolume:
    value: Decimal
    clamped: bool


def max_quantity_for(entry: CatalogItem | None) -> int:
    """RN-12: 1000 solo para entradas `bulk`; el resto y los personalizados, 50 (spec 01 RN-03)."""
    return MAX_BULK_QUANTITY if entry is not None and entry.bulk else MAX_QUANTITY


def resolve_quantity(
    entry: CatalogItem | None,
    quantity: int,
    fill_level: FillLevel | None,
    policy: VolumePolicy,
) -> ResolvedQuantity | None:
    """Traduce lo que propone el modelo a una cantidad representativa (RN-1).

    Con `fill_level` y una entrada que defina `fill_levels` GANA la franja: `quantity` cuenta
    contenedores (estanterías, armarios) y el resultado es `contenedores × fill_levels[franja]`.
    Una entrada `bulk` o con franja es siempre aproximada. Devuelve None si la cantidad no es
    positiva (la detección se descarta).
    """
    if quantity <= 0:
        return None
    limit = max_quantity_for(entry)
    if entry is not None and entry.fill_levels is not None and fill_level is not None:
        wanted = quantity * entry.fill_levels[fill_level]
        return ResolvedQuantity(min(wanted, limit), approximate=True, clamped=wanted > limit)
    approximate = entry is not None and entry.bulk
    return ResolvedQuantity(min(quantity, limit), approximate=approximate, clamped=quantity > limit)


def volume_from_dimensions(dimensions: Dimensions, policy: VolumePolicy) -> EstimatedVolume:
    """RN-2: volumen de un objeto sin catalogar = producto de sus dimensiones, acotado."""
    raw = dimensions.volume_m3
    value = min(max(raw, policy.uncataloged_min_m3), policy.uncataloged_max_m3)
    return EstimatedVolume(value, clamped=value != raw)


def cap_quantity_by_volume(
    quantity: int, unit_volume_m3: Decimal, policy: VolumePolicy
) -> ResolvedQuantity:
    """RN-12: tope del volumen total de la línea. Recorta la cantidad (nunca por debajo de 1)."""
    allowed = max(1, int(policy.max_object_volume_m3 // unit_volume_m3))
    value = min(quantity, allowed)
    return ResolvedQuantity(value, approximate=False, clamped=value != quantity)
