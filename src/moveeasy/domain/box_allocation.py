"""Spec 06 RN-16..RN-18: reparto de objetos en cajas. Función pura y determinista.

Por habitación (las cajas no mezclan habitaciones), separando delicados de no delicados, agrupando
por tamaño de caja y con first-fit decreasing sobre la capacidad útil de la spec 02
(`volumen de caja × fill_factor`). Las unidades idénticas NO se expanden una a una: para cada
objeto se calcula cuántas caben en cada hueco, así el coste depende del número de objetos
distintos y no de sus cantidades (hasta 1000).

Dos fuentes de contenido (spec 06 RN-19):
- `items`: objetos reales `boxable`, indivisibles.
- `fluid`: contenido estimado de la spec 02 (volumen divisible), que rellena los huecos.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from moveeasy.domain.enums import BoxSize
from moveeasy.domain.exceptions import InvalidInventoryError, PlanTooLargeError

# Orden por tamaño (el orden alfabético de los valores no lo es)
BOX_ORDER: tuple[BoxSize, ...] = (BoxSize.PEQUENA, BoxSize.MEDIANA, BoxSize.GRANDE)


class OutsideReason(StrEnum):
    EXCEEDS_LARGEST_BOX = "exceeds_largest_box"  # su unidad no cabe ni en la caja más grande
    NO_VOLUME = "no_volume"  # sin volumen (sin catalogar y sin dimensiones): no se puede encajar


@dataclass(frozen=True)
class BoxableItem:
    item_id: str
    catalog_key: str | None
    name: str
    quantity: int
    unit_volume: Decimal
    fragile: bool
    desired_box: BoxSize  # tamaño preferido; sube al siguiente que quepa si la unidad no cabe
    provisional: bool = False

    def __post_init__(self) -> None:
        if not self.unit_volume.is_finite() or self.unit_volume < 0:
            raise InvalidInventoryError("volumen unitario negativo o no finito")
        if (
            isinstance(self.quantity, bool)
            or not isinstance(self.quantity, int)
            or self.quantity < 1
        ):
            raise InvalidInventoryError("cantidad inválida")


@dataclass(frozen=True)
class FluidLine:
    """Contenido estimado de la spec 02: volumen divisible que rellena huecos."""

    label: str
    volume: Decimal
    box: BoxSize
    fragile: bool
    kind: str | None

    def __post_init__(self) -> None:
        if not self.volume.is_finite() or self.volume < 0:
            raise InvalidInventoryError("volumen estimado negativo o no finito")


@dataclass(frozen=True)
class RoomAllocationInput:
    room_key: str
    items: tuple[BoxableItem, ...]
    fluid: tuple[FluidLine, ...]


@dataclass(frozen=True)
class BoxLine:
    item_id: str | None  # None en las líneas estimadas
    label: str
    quantity: int  # unidades (1 en las estimadas)
    volume: Decimal
    estimated: bool
    provisional: bool
    fragile: bool


@dataclass(frozen=True)
class PlanBox:
    id: str  # {habitación}-{tamaño}-{n}, estable
    room_key: str
    size: BoxSize
    fragile: bool  # toda la caja es delicada: nunca se mezclan
    capacity: Decimal  # capacidad útil
    used_volume: Decimal
    lines: tuple[BoxLine, ...]

    @property
    def fill_percent(self) -> Decimal:
        return (self.used_volume / self.capacity * 100).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )

    @property
    def fragile_item_ids(self) -> tuple[str, ...]:
        if not self.fragile:
            return ()
        ids = dict.fromkeys(line.item_id for line in self.lines if line.item_id is not None)
        return tuple(ids)

    @property
    def has_provisional(self) -> bool:
        return any(line.provisional for line in self.lines)


@dataclass(frozen=True)
class OutsideItem:
    item_id: str
    name: str
    quantity: int
    unit_volume: Decimal
    reason: OutsideReason
    provisional: bool


@dataclass(frozen=True)
class RoomAllocation:
    room_key: str
    boxes: tuple[PlanBox, ...]
    outside: tuple[OutsideItem, ...]


def usable_capacities(
    box_volumes: Mapping[BoxSize, Decimal], fill_factor: Decimal
) -> Mapping[BoxSize, Decimal]:
    """Capacidad útil por tamaño: volumen de la caja × factor de llenado (spec 02)."""
    if set(box_volumes) != set(BoxSize):
        raise InvalidInventoryError("faltan tamaños de caja")
    return {size: box_volumes[size] * fill_factor for size in BOX_ORDER}


class _Budget:
    """Cajas que aún se pueden abrir. Aborta EN CUANTO se supera, así una entrada enorme no hace
    trabajo de más antes de ser rechazada."""

    def __init__(self, limit: int | None) -> None:
        self.left = limit

    def open_box(self) -> None:
        if self.left is None:
            return
        if self.left <= 0:
            raise PlanTooLargeError("el plan supera el máximo de cajas")
        self.left -= 1


class _OpenBox:
    __slots__ = ("capacity", "fragile", "lines", "remaining", "size")

    def __init__(self, size: BoxSize, fragile: bool, capacity: Decimal) -> None:
        self.size = size
        self.fragile = fragile
        self.capacity = capacity
        self.remaining = capacity
        self.lines: list[BoxLine] = []

    def put(self, line: BoxLine) -> None:
        self.lines.append(line)
        self.remaining -= line.volume


def _fitting_size(
    unit: Decimal, desired: BoxSize, capacities: Mapping[BoxSize, Decimal]
) -> BoxSize | None:
    """El tamaño preferido o, si la unidad no cabe, el siguiente más grande que la admita."""
    for size in BOX_ORDER[BOX_ORDER.index(desired) :]:
        if unit <= capacities[size]:
            return size
    return None


def _place_item(
    boxes: list[_OpenBox],
    active: list[_OpenBox],
    item: BoxableItem,
    size: BoxSize,
    cap: Decimal,
    budget: _Budget,
) -> None:
    """`active` son las cajas con hueco para el objeto más pequeño que queda por colocar: las
    demás ya no admiten nada y no se vuelven a recorrer."""
    pending = item.quantity
    unit = item.unit_volume
    for box in active:  # first-fit: huecos de las cajas ya abiertas
        if pending == 0:
            break
        fits = min(pending, int(box.remaining // unit))
        if fits:
            box.put(_item_line(item, fits))
            pending -= fits
    while pending:  # cajas nuevas, llenas por bloques de unidades idénticas
        budget.open_box()
        box = _OpenBox(size, item.fragile, cap)
        boxes.append(box)
        active.append(box)
        fits = min(pending, int(cap // unit))
        box.put(_item_line(item, fits))
        pending -= fits


def _item_line(item: BoxableItem, quantity: int) -> BoxLine:
    return BoxLine(
        item_id=item.item_id,
        label=item.name,
        quantity=quantity,
        volume=item.unit_volume * quantity,
        estimated=False,
        provisional=item.provisional,
        fragile=item.fragile,
    )


def _place_fluid(
    boxes: list[_OpenBox], line: FluidLine, size: BoxSize, cap: Decimal, budget: _Budget
) -> None:
    pending = line.volume
    for box in boxes:
        if pending <= 0:
            break
        take = min(pending, box.remaining)
        if take > 0:
            box.put(_fluid_line(line, take))
            pending -= take
    while pending > 0:
        budget.open_box()
        box = _OpenBox(size, line.fragile, cap)
        boxes.append(box)
        take = min(pending, cap)
        box.put(_fluid_line(line, take))
        pending -= take


def _fluid_line(line: FluidLine, volume: Decimal) -> BoxLine:
    return BoxLine(None, line.label, 1, volume, True, False, line.fragile)


def _item_order(item: BoxableItem) -> tuple[Decimal, str, str, str]:
    # Total y determinista: no depende del orden de entrada
    return (-item.unit_volume, item.catalog_key or "", item.name, item.item_id)


def allocate_room(
    room: RoomAllocationInput,
    capacities: Mapping[BoxSize, Decimal],
    *,
    max_boxes: int | None = None,
) -> RoomAllocation:
    return _allocate_room(room, capacities, _Budget(max_boxes))


def _allocate_room(
    room: RoomAllocationInput, capacities: Mapping[BoxSize, Decimal], budget: _Budget
) -> RoomAllocation:
    outside: list[OutsideItem] = []
    groups: dict[tuple[BoxSize, bool], list[BoxableItem]] = {}
    for item in sorted(room.items, key=_item_order):
        if item.unit_volume == 0:
            outside.append(_outside(item, OutsideReason.NO_VOLUME))
            continue
        size = _fitting_size(item.unit_volume, item.desired_box, capacities)
        if size is None:
            outside.append(_outside(item, OutsideReason.EXCEEDS_LARGEST_BOX))
            continue
        groups.setdefault((size, item.fragile), []).append(item)

    fluids: dict[tuple[BoxSize, bool], list[FluidLine]] = {}
    for line in sorted(room.fluid, key=lambda f: (-f.volume, f.label)):
        if line.volume > 0:
            fluids.setdefault((line.box, line.fragile), []).append(line)

    boxes: list[PlanBox] = []
    counters = dict.fromkeys(BOX_ORDER, 0)
    for size in BOX_ORDER:
        for fragile in (False, True):
            key = (size, fragile)
            open_boxes: list[_OpenBox] = []
            active: list[_OpenBox] = []
            group = groups.get(key, [])
            smallest = group[-1].unit_volume if group else Decimal(0)  # orden descendente
            for item in group:
                _place_item(open_boxes, active, item, size, capacities[size], budget)
                active = [b for b in active if b.remaining >= smallest]
            for line in fluids.get(key, ()):
                _place_fluid(open_boxes, line, size, capacities[size], budget)
            for box in open_boxes:
                counters[size] += 1
                boxes.append(
                    PlanBox(
                        id=f"{room.room_key}-{size.value}-{counters[size]}",
                        room_key=room.room_key,
                        size=size,
                        fragile=box.fragile,
                        capacity=box.capacity,
                        used_volume=box.capacity - box.remaining,
                        lines=tuple(box.lines),
                    )
                )
    return RoomAllocation(room.room_key, tuple(boxes), tuple(outside))


def _outside(item: BoxableItem, reason: OutsideReason) -> OutsideItem:
    return OutsideItem(
        item.item_id, item.name, item.quantity, item.unit_volume, reason, item.provisional
    )


def allocate_rooms(
    rooms: Sequence[RoomAllocationInput],
    capacities: Mapping[BoxSize, Decimal],
    *,
    max_boxes: int | None = None,
) -> tuple[RoomAllocation, ...]:
    """`max_boxes` acota el plan ENTERO (todas las habitaciones): `PlanTooLargeError` al pasarlo."""
    budget = _Budget(max_boxes)
    return tuple(_allocate_room(room, capacities, budget) for room in rooms)
