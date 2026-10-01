from collections.abc import Mapping
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr

from moveeasy.application.dto import (
    EstimatePackingCommand,
    ItemInput,
    PackingPlanResult,
    RoomInput,
)
from moveeasy.domain.constants import MAX_ITEMS, MAX_ROOMS, MIN_ROOMS
from moveeasy.domain.enums import (
    BoxSize,
    ContentLevel,
    Material,
    MaterialUnit,
    RoomType,
)
from moveeasy.domain.packing import MaterialLine, RoomPacking

# --- Request (§8): estricto. Un campo desconocido, un tipo flojo o NaN/Infinity -> 422 ---------


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ItemRequest(_StrictModel):
    catalog_key: StrictStr
    quantity: StrictInt  # ni "1" ni 1.5 ni true
    # Solo se usa con `otro`; para el resto el servidor lo ignora. Acepta "0.40" o 0.4.
    estimated_volume_m3: Annotated[Decimal, Field(allow_inf_nan=False)] | None = None


class RoomRequest(_StrictModel):
    label: StrictStr
    room_type: RoomType  # str -> enum del dominio; un valor desconocido es un 422
    items: Annotated[list[ItemRequest], Field(max_length=MAX_ITEMS)]


class EstimatePackingRequest(_StrictModel):
    content_level: ContentLevel
    rooms: Annotated[list[RoomRequest], Field(min_length=MIN_ROOMS, max_length=MAX_ROOMS)]

    def to_command(self) -> EstimatePackingCommand:
        return EstimatePackingCommand(
            content_level=self.content_level,
            rooms=tuple(
                RoomInput(
                    label=room.label,
                    room_type=room.room_type,
                    items=tuple(
                        ItemInput(i.catalog_key, i.quantity, i.estimated_volume_m3)
                        for i in room.items
                    ),
                )
                for room in self.rooms
            ),
        )


# --- Response (§8) -----------------------------------------------------------------------------


class BoxCounts(BaseModel):
    """Los tres tamaños siempre presentes, aunque valgan 0."""

    pequena: int
    mediana: int
    grande: int

    @classmethod
    def from_mapping(cls, boxes: Mapping[BoxSize, int]) -> "BoxCounts":
        return cls(
            pequena=boxes[BoxSize.PEQUENA],
            mediana=boxes[BoxSize.MEDIANA],
            grande=boxes[BoxSize.GRANDE],
        )


class RoomPackingResponse(BaseModel):
    label: str
    room_type: RoomType
    boxes: BoxCounts
    fragile_boxes: int
    content_volume_m3: str  # string con 2 decimales (ROUND_HALF_UP)
    furniture_volume_m3: str

    @classmethod
    def from_room(cls, room: RoomPacking) -> "RoomPackingResponse":
        return cls(
            label=room.label,
            room_type=room.room_type,
            boxes=BoxCounts.from_mapping(room.boxes),
            fragile_boxes=room.fragile_boxes,
            content_volume_m3=str(room.content_volume.rounded()),
            furniture_volume_m3=str(room.furniture_volume.rounded()),
        )


class MaterialLineResponse(BaseModel):
    material: Material
    quantity: int
    unit: MaterialUnit

    @classmethod
    def from_line(cls, line: MaterialLine) -> "MaterialLineResponse":
        return cls(material=line.material, quantity=line.quantity, unit=line.unit)


class EstimatePackingResponse(BaseModel):
    content_level: ContentLevel
    rules_version: str
    catalog_version: str
    rooms: list[RoomPackingResponse]
    boxes_to_buy: BoxCounts
    fragile_boxes: int
    materials: list[MaterialLineResponse]
    furniture_volume_m3: str
    boxed_volume_m3: str
    total_volume_m3: str
    warnings: list[str]

    @classmethod
    def from_result(cls, result: PackingPlanResult) -> "EstimatePackingResponse":
        return cls(
            content_level=result.content_level,
            rules_version=result.rules_version,
            catalog_version=result.catalog_version,
            rooms=[RoomPackingResponse.from_room(r) for r in result.rooms],
            boxes_to_buy=BoxCounts.from_mapping(result.boxes_to_buy),
            fragile_boxes=result.fragile_boxes,
            materials=[MaterialLineResponse.from_line(m) for m in result.materials],
            furniture_volume_m3=str(result.furniture_volume),
            boxed_volume_m3=str(result.boxed_volume),
            total_volume_m3=str(result.total_volume),
            warnings=sorted(w.value for w in result.warnings),
        )
