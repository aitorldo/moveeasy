"""Spec 06 RN-16..RN-21: plan de cajas detallado. Un único cálculo de dominio.

Combina DOS fuentes de contenido por habitación (RN-19):
(a) los objetos `boxable` del inventario, repartidos con first-fit decreasing (`box_allocation`);
(b) el contenido estimado de la spec 02 (perfiles de mueble y contenido base de la habitación),
    como líneas de volumen divisible que rellenan huecos.

Para cada tipo de contenido y habitación se DESCUENTA del estimado el volumen inventariado de ese
tipo (mínimo 0): sin doble contabilización y sin que un solo objeto borre toda la estimación.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from moveeasy.domain.box_allocation import (
    BOX_ORDER,
    BoxableItem,
    FluidLine,
    OutsideItem,
    PlanBox,
    RoomAllocation,
    RoomAllocationInput,
    allocate_rooms,
    fitting_size,
    usable_capacities,
)
from moveeasy.domain.constants import MAX_ROOMS, MIN_ROOMS
from moveeasy.domain.enums import (
    BoxSize,
    ContentKind,
    ContentLevel,
    ItemCategory,
    PackingWarning,
    RoomType,
)
from moveeasy.domain.exceptions import InvalidInventoryError
from moveeasy.domain.materials import MaterialUnits, compute_materials
from moveeasy.domain.packing import MaterialLine, PackingRules


@dataclass(frozen=True)
class PlanItem:
    """Un objeto del inventario ya resuelto (volumen, categoría y preferencia de caja)."""

    item_id: str
    catalog_key: str | None
    name: str
    quantity: int
    unit_volume: Decimal | None  # None: pendiente de revisión y sin volumen
    category: ItemCategory
    fragile: bool
    boxable: bool
    provisional: bool = False  # needs_review (RN-20)
    is_estimated: bool = False  # volumen estimado por el modelo
    preferred_box: BoxSize | None = None

    @property
    def total_volume(self) -> Decimal:
        return Decimal(0) if self.unit_volume is None else self.unit_volume * self.quantity


@dataclass(frozen=True)
class PlanRoom:
    key: str
    label: str
    room_type: RoomType
    items: tuple[PlanItem, ...]


class EstimateStatus(StrEnum):
    ESTIMATED = "estimated"  # contenido estimado (no inventariado)
    DEDUCTED = "deducted"  # estimado restante tras descontar el inventario del usuario


@dataclass(frozen=True)
class EstimatedLine:
    """Contenido estimado de un tipo en una habitación (spec 06 RN-19)."""

    kind: ContentKind
    estimated: Decimal  # lo que estima la spec 02 (ya con el nivel de contenido)
    inventoried: Decimal  # volumen inventariado de ese tipo que entra en caja
    status: EstimateStatus
    box: BoxSize
    fragile: bool

    @property
    def remaining(self) -> Decimal:
        """Lo que sigue repartiéndose como contenido estimado: máx(0, estimado − inventariado)."""
        return max(self.estimated - self.inventoried, Decimal(0))

    @property
    def inventory_exceeds_estimate(self) -> bool:
        return self.inventoried > self.estimated


@dataclass(frozen=True)
class RoomPlan:
    room_key: str
    label: str
    room_type: RoomType
    boxes: tuple[PlanBox, ...]
    outside: tuple[OutsideItem, ...]
    estimated_lines: tuple[EstimatedLine, ...]
    boxes_by_size: Mapping[BoxSize, int]
    fragile_boxes: int
    content_volume: Decimal  # lo que va en cajas (objetos reales + contenido estimado)
    furniture_volume: Decimal  # lo que NO va en caja
    provisional_count: int
    provisional_volume: Decimal


@dataclass(frozen=True)
class DetailedPlan:
    rooms: tuple[RoomPlan, ...]
    boxes_to_buy: Mapping[BoxSize, int]
    fragile_boxes: int
    materials: tuple[MaterialLine, ...]
    furniture_volume: Decimal
    boxed_volume: Decimal
    total_volume: Decimal
    content_level: ContentLevel
    rules_version: str
    catalog_version: str
    provisional_count: int
    provisional_volume: Decimal
    warnings: frozenset[PackingWarning]


def _ceil(value: Decimal) -> int:
    whole, rest = divmod(value, Decimal(1))
    return int(whole) + (1 if rest else 0)


class PlanCalculator:
    """Función pura: mismas entradas, mismo plan (RN-17)."""

    def calculate(
        self,
        rooms: Sequence[PlanRoom],
        content_level: ContentLevel,
        rules: PackingRules,
        catalog_version: str,
        *,
        max_boxes: int | None = None,
    ) -> DetailedPlan:
        if not MIN_ROOMS <= len(rooms) <= MAX_ROOMS:
            raise InvalidInventoryError(
                f"el número de habitaciones debe estar en [{MIN_ROOMS}, {MAX_ROOMS}]"
            )
        caps = usable_capacities(
            {s: spec.volume_m3 for s, spec in rules.boxes.items()}, rules.fill_factor
        )
        multiplier = rules.level_multipliers[content_level]

        estimated = [self._estimated_lines(r, multiplier, rules, caps) for r in rooms]
        inputs = [
            RoomAllocationInput(
                room.key,
                tuple(self._boxable(i, rules) for i in room.items if i.boxable),
                tuple(
                    FluidLine(
                        line.kind.value, line.remaining, line.box, line.fragile, line.kind.value
                    )
                    for line in lines
                    if line.remaining > 0
                ),
            )
            for room, lines in zip(rooms, estimated, strict=True)
        ]
        allocations = allocate_rooms(inputs, caps, max_boxes=max_boxes)

        room_plans = tuple(
            self._room_plan(room, lines, alloc)
            for room, lines, alloc in zip(rooms, estimated, allocations, strict=True)
        )
        to_buy = {
            size: self._with_margin(
                sum(p.boxes_by_size[size] for p in room_plans), rules.safety_margin
            )
            for size in BoxSize
        }
        fragile_boxes = sum(p.fragile_boxes for p in room_plans)
        furniture = sum((p.furniture_volume for p in room_plans), Decimal(0))  # RN-09
        boxed = sum(  # RN-10: cajas por habitación (sin margen) × volumen de la caja
            (
                n * rules.boxes[size].volume_m3
                for p in room_plans
                for size, n in p.boxes_by_size.items()
            ),
            Decimal(0),
        )
        unboxed = [
            MaterialUnits(i.quantity, i.fragile, i.category, i.unit_volume or Decimal(0))
            for room, plan in zip(rooms, room_plans, strict=True)
            for i in self._unboxed_items(room, plan)
        ]
        materials = compute_materials(unboxed, to_buy, fragile_boxes, rules)
        every_item = [i for r in rooms for i in r.items]
        warnings: set[PackingWarning] = set()
        if sum(to_buy.values()) == 0 and furniture == 0:  # RN-21 (spec 02)
            warnings.add(PackingWarning.EMPTY_PLAN)
        if any(i.is_estimated for i in every_item):
            warnings.add(PackingWarning.ESTIMATED_ITEMS_INCLUDED)
        if any(sum(p.boxes_by_size.values()) == 0 for p in room_plans):
            warnings.add(PackingWarning.ROOM_WITHOUT_BOXES)
        return DetailedPlan(
            rooms=room_plans,
            boxes_to_buy=to_buy,
            fragile_boxes=fragile_boxes,
            materials=materials,
            furniture_volume=furniture,
            boxed_volume=boxed,
            total_volume=furniture + boxed,
            content_level=content_level,
            rules_version=rules.version,
            catalog_version=catalog_version,
            provisional_count=sum(p.provisional_count for p in room_plans),
            provisional_volume=sum((p.provisional_volume for p in room_plans), Decimal(0)),
            warnings=frozenset(warnings),
        )

    # --- Contenido estimado (spec 02 §5.1) ------------------------------------------------------

    @staticmethod
    def _estimated_lines(
        room: PlanRoom,
        multiplier: Decimal,
        rules: PackingRules,
        caps: Mapping[BoxSize, Decimal],
    ) -> list[EstimatedLine]:
        content: dict[ContentKind, Decimal] = {}
        for item in room.items:  # RN-01(a); RN-03: sin perfil no aporta nada
            for rule in rules.item_contents.get(item.catalog_key or "", ()):
                content[rule.kind] = (
                    content.get(rule.kind, Decimal(0)) + rule.volume_m3 * item.quantity
                )
        for rule in rules.room_base_contents[room.room_type]:  # RN-01(b)
            content[rule.kind] = content.get(rule.kind, Decimal(0)) + rule.volume_m3

        # Solo descuenta lo que se empaqueta en el MISMO grupo de cajas (tamaño y delicadeza) que
        # el contenido estimado de su tipo: así quitar volumen estimado de un grupo y añadirlo a
        # otro no puede reducir cajas, y añadir un objeto nunca baja el volumen del plan.
        inventoried: dict[ContentKind, Decimal] = {}
        for item in room.items:
            kind = rules.category_content_kinds.get(item.category)
            if not item.boxable or kind is None or item.unit_volume is None:
                continue
            desired = PlanCalculator._boxable(item, rules).desired_box
            size = fitting_size(item.unit_volume, desired, caps) if item.unit_volume > 0 else None
            packing = rules.kind_packing[kind]
            if size is packing.box_size and item.fragile == packing.fragile:
                inventoried[kind] = inventoried.get(kind, Decimal(0)) + item.total_volume

        lines = []
        for kind, estimated in content.items():
            packing = rules.kind_packing[kind]
            real = inventoried.get(kind, Decimal(0))
            status = EstimateStatus.DEDUCTED if real > 0 else EstimateStatus.ESTIMATED
            lines.append(
                EstimatedLine(
                    kind, estimated * multiplier, real, status, packing.box_size, packing.fragile
                )
            )
        return sorted(lines, key=lambda line: line.kind.value)

    @staticmethod
    def _boxable(item: PlanItem, rules: PackingRules) -> BoxableItem:
        desired = item.preferred_box
        if desired is None:  # sin preferencia: el tamaño que la spec 02 da a su tipo de contenido
            kind = rules.category_content_kinds.get(item.category)
            desired = rules.kind_packing[kind].box_size if kind is not None else BoxSize.MEDIANA
        return BoxableItem(
            item_id=item.item_id,
            catalog_key=item.catalog_key,
            name=item.name,
            quantity=item.quantity,
            unit_volume=item.unit_volume or Decimal(0),
            fragile=item.fragile,
            desired_box=desired,
            provisional=item.provisional,
        )

    # --- Resultado por habitación ---------------------------------------------------------------

    @staticmethod
    def _room_plan(
        room: PlanRoom,
        lines: list[EstimatedLine],
        alloc: RoomAllocation,
    ) -> RoomPlan:
        by_size = dict.fromkeys(BOX_ORDER, 0)
        for box in alloc.boxes:
            by_size[box.size] += 1
        outside_ids = {o.item_id for o in alloc.outside}
        furniture = sum(
            (i.total_volume for i in room.items if not i.boxable or i.item_id in outside_ids),
            Decimal(0),
        )
        pending = [i for i in room.items if i.provisional]
        return RoomPlan(
            room_key=room.key,
            label=room.label,
            room_type=room.room_type,
            boxes=alloc.boxes,
            outside=alloc.outside,
            estimated_lines=tuple(lines),
            boxes_by_size=by_size,
            fragile_boxes=sum(1 for b in alloc.boxes if b.fragile),
            content_volume=sum((line.volume for b in alloc.boxes for line in b.lines), Decimal(0)),
            furniture_volume=furniture,
            provisional_count=len(pending),
            provisional_volume=sum((i.total_volume for i in pending), Decimal(0)),
        )

    @staticmethod
    def _unboxed_items(room: PlanRoom, plan: RoomPlan) -> list[PlanItem]:
        outside_ids = {o.item_id for o in plan.outside}
        return [i for i in room.items if not i.boxable or i.item_id in outside_ids]

    @staticmethod
    def _with_margin(total: int, margin: Decimal) -> int:
        if total == 0:
            return 0
        return _ceil(Decimal(total) * (1 + margin))  # spec 02 RN-08


def empty_plan(
    content_level: ContentLevel, rules: PackingRules, catalog_version: str
) -> DetailedPlan:
    """Plan sin habitaciones con objetos (todas se omiten): cero cajas y aviso `EMPTY_PLAN`."""
    return DetailedPlan(
        rooms=(),
        boxes_to_buy=dict.fromkeys(BoxSize, 0),
        fragile_boxes=0,
        materials=(),
        furniture_volume=Decimal(0),
        boxed_volume=Decimal(0),
        total_volume=Decimal(0),
        content_level=content_level,
        rules_version=rules.version,
        catalog_version=catalog_version,
        provisional_count=0,
        provisional_volume=Decimal(0),
        warnings=frozenset({PackingWarning.EMPTY_PLAN}),
    )
