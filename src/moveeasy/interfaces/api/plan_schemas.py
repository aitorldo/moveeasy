"""Respuesta del plan de cajas detallado (spec 06 RN-18)."""

from typing import Any
from uuid import UUID

from pydantic import BaseModel

from moveeasy.application.build_packing_plan import PackingPlanView
from moveeasy.domain.box_allocation import BoxLine, OutsideItem, PlanBox
from moveeasy.domain.enums import BoxSize, ContentLevel, RoomType
from moveeasy.domain.plan_calculator import EstimatedLine, EstimateStatus, RoomPlan
from moveeasy.interfaces.api.inventory_schemas import volume_2dp, volume_exact
from moveeasy.interfaces.api.packing_schemas import BoxCounts, MaterialLineResponse

_NOTES = {  # marcas visibles de las líneas estimadas (spec 06 RN-19)
    EstimateStatus.ESTIMATED: "contenido estimado (no inventariado)",
    EstimateStatus.DEDUCTED: "contenido estimado restante tras descontar tu inventario",
}


class BoxContentResponse(BaseModel):
    item_id: UUID | None  # None en las líneas de contenido estimado
    name: str
    quantity: int
    volume_m3: str
    estimated: bool  # contenido estimado de la spec 02, no un objeto inventariado
    provisional: bool  # objeto pendiente de revisión (needs_review)
    fragile: bool

    @classmethod
    def from_line(cls, line: BoxLine) -> "BoxContentResponse":
        return cls(
            item_id=UUID(line.item_id) if line.item_id else None,
            name=line.label,
            quantity=line.quantity,
            volume_m3=volume_exact(line.volume),
            estimated=line.estimated,
            provisional=line.provisional,
            fragile=line.fragile,
        )


class FragileItemResponse(BaseModel):
    item_id: UUID
    name: str


class BoxResponse(BaseModel):
    id: str  # estable: {habitación}-{tamaño}-{n}
    room_id: UUID
    size: BoxSize
    fragile: bool
    fill_percent: str  # sobre la capacidad útil
    used_volume_m3: str
    capacity_m3: str
    has_provisional: bool
    fragile_items: list[FragileItemResponse]
    contents: list[BoxContentResponse]

    @classmethod
    def from_box(cls, box: PlanBox) -> "BoxResponse":
        names = {ln.item_id: ln.label for ln in box.lines if ln.item_id}
        return cls(
            id=box.id,
            room_id=UUID(box.room_key),
            size=box.size,
            fragile=box.fragile,
            fill_percent=str(box.fill_percent),
            used_volume_m3=volume_exact(box.used_volume),
            capacity_m3=volume_exact(box.capacity),
            has_provisional=box.has_provisional,
            fragile_items=[
                FragileItemResponse(item_id=UUID(i), name=names[i]) for i in box.fragile_item_ids
            ],
            contents=[BoxContentResponse.from_line(ln) for ln in box.lines],
        )


class OutsideItemResponse(BaseModel):
    item_id: UUID
    name: str
    quantity: int
    unit_volume_m3: str | None
    reason: str
    provisional: bool

    @classmethod
    def from_outside(cls, item: OutsideItem) -> "OutsideItemResponse":
        return cls(
            item_id=UUID(item.item_id),
            name=item.name,
            quantity=item.quantity,
            unit_volume_m3=volume_exact(item.unit_volume) if item.unit_volume else None,
            reason=item.reason.value,
            provisional=item.provisional,
        )


class EstimatedLineResponse(BaseModel):
    kind: str
    status: EstimateStatus
    note: str
    estimated_volume_m3: str  # lo que estima la spec 02
    inventoried_volume_m3: str  # lo que ya has inventariado de ese tipo (entra en caja)
    remaining_volume_m3: str  # estimado − inventariado, mínimo 0: lo que se reparte como estimado
    inventory_exceeds_estimate: bool  # tu inventario supera la estimación
    box_size: BoxSize
    fragile: bool

    @classmethod
    def from_line(cls, line: EstimatedLine) -> "EstimatedLineResponse":
        return cls(
            kind=line.kind.value,
            status=line.status,
            note=_NOTES[line.status],
            estimated_volume_m3=volume_2dp(line.estimated),
            inventoried_volume_m3=volume_2dp(line.inventoried),
            remaining_volume_m3=volume_2dp(line.remaining),
            inventory_exceeds_estimate=line.inventory_exceeds_estimate,
            box_size=line.box,
            fragile=line.fragile,
        )


class ProvisionalResponse(BaseModel):
    count: int
    volume_m3: str


class RoomPlanResponse(BaseModel):
    room_id: UUID
    name: str
    room_type: RoomType
    boxes_by_size: BoxCounts
    fragile_boxes: int
    content_volume_m3: str
    furniture_volume_m3: str
    provisional: ProvisionalResponse
    boxes: list[BoxResponse]
    outside_boxes: list[OutsideItemResponse]
    estimated_content: list[EstimatedLineResponse]

    @classmethod
    def from_room(cls, room: RoomPlan) -> "RoomPlanResponse":
        return cls(
            room_id=UUID(room.room_key),
            name=room.label,
            room_type=room.room_type,
            boxes_by_size=BoxCounts.from_mapping(room.boxes_by_size),
            fragile_boxes=room.fragile_boxes,
            content_volume_m3=volume_2dp(room.content_volume),
            furniture_volume_m3=volume_2dp(room.furniture_volume),
            provisional=ProvisionalResponse(
                count=room.provisional_count, volume_m3=volume_2dp(room.provisional_volume)
            ),
            boxes=[BoxResponse.from_box(b) for b in room.boxes],
            outside_boxes=[OutsideItemResponse.from_outside(o) for o in room.outside],
            estimated_content=[EstimatedLineResponse.from_line(ln) for ln in room.estimated_lines],
        )


class OmittedRoomResponse(BaseModel):
    room_id: UUID
    name: str


class PackingPlanResponse(BaseModel):
    content_level: ContentLevel
    rules_version: str
    catalog_version: str
    boxes_to_buy: BoxCounts
    boxes_planned: BoxCounts  # sin margen: las que se etiquetarán
    fragile_boxes: int
    materials: list[MaterialLineResponse]
    furniture_volume_m3: str
    boxed_volume_m3: str
    total_volume_m3: str
    provisional: ProvisionalResponse
    rooms: list[RoomPlanResponse]
    omitted_rooms: list[OmittedRoomResponse]
    warnings: list[str]

    @classmethod
    def from_view(cls, view: PackingPlanView) -> "PackingPlanResponse":
        plan = view.plan
        planned: dict[BoxSize, int] = {
            size: sum(r.boxes_by_size[size] for r in plan.rooms) for size in BoxSize
        }
        data: dict[str, Any] = {
            "content_level": plan.content_level,
            "rules_version": plan.rules_version,
            "catalog_version": plan.catalog_version,
            "boxes_to_buy": BoxCounts.from_mapping(plan.boxes_to_buy),
            "boxes_planned": BoxCounts.from_mapping(planned),
            "fragile_boxes": plan.fragile_boxes,
            "materials": [MaterialLineResponse.from_line(m) for m in plan.materials],
            "furniture_volume_m3": volume_2dp(plan.furniture_volume),
            "boxed_volume_m3": volume_2dp(plan.boxed_volume),
            "total_volume_m3": volume_2dp(plan.total_volume),
            "provisional": ProvisionalResponse(
                count=plan.provisional_count, volume_m3=volume_2dp(plan.provisional_volume)
            ),
            "rooms": [RoomPlanResponse.from_room(r) for r in plan.rooms],
            "omitted_rooms": [
                OmittedRoomResponse(room_id=r.id, name=r.name) for r in view.omitted_rooms
            ],
            "warnings": sorted(w.value for w in plan.warnings),
        }
        return cls(**data)
