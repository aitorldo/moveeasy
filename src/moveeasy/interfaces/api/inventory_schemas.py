"""Esquemas del inventario (spec 06 §7). Todas las peticiones son `extra="forbid"` y NO tienen
campos para `owner_id`, `source`, `status`, `volume_source` ni volúmenes de objetos de catálogo:
el cliente no puede asignarlos (RN-11, asignación masiva imposible)."""

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StringConstraints,
    model_validator,
)

from moveeasy.application.inventory import (
    ImportResult,
    ItemAction,
    MoveDetail,
    ProposalItem,
    RoomDetail,
)
from moveeasy.domain.constants import (
    MAX_BULK_QUANTITY,
    MAX_DIMENSION_CM,
    MAX_NAME_LENGTH,
    MAX_NOTES_LENGTH,
)
from moveeasy.domain.enums import ImportMode, ItemCategory, RoomType
from moveeasy.domain.inventory import Dimensions, Move, Room, RoomItem

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_NAME_LENGTH)
]
CatalogKey = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,49}$")]
Notes = Annotated[str, StringConstraints(max_length=MAX_NOTES_LENGTH)]
Quantity = Annotated[StrictInt, Field(ge=1, le=MAX_BULK_QUANTITY)]  # ni "1" ni 1.5 ni true
VolumeIn = Annotated[Decimal, Field(gt=0, le=5, allow_inf_nan=False)]
# Orden de los grupos de una habitación: `otro` siempre al final
_GROUP_ORDER = (*(c for c in ItemCategory if c is not ItemCategory.OTRO), ItemCategory.OTRO)
MAX_IMPORT_ITEMS = 2000  # cota del esquema; el límite real por habitación lo aplica el repositorio


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _require_some_field(model: BaseModel) -> None:
    if not model.model_fields_set:
        raise ValueError("indica al menos un campo")


def _no_explicit_null(model: BaseModel, *names: str) -> None:
    for name in names:
        if name in model.model_fields_set and getattr(model, name) is None:
            raise ValueError(f"{name} no puede ser nulo")


class DimensionsIn(_Strict):
    width_cm: Annotated[Decimal, Field(gt=0, le=MAX_DIMENSION_CM, allow_inf_nan=False)]
    depth_cm: Annotated[Decimal, Field(gt=0, le=MAX_DIMENSION_CM, allow_inf_nan=False)]
    height_cm: Annotated[Decimal, Field(gt=0, le=MAX_DIMENSION_CM, allow_inf_nan=False)]

    def to_domain(self) -> Dimensions:
        return Dimensions(self.width_cm, self.depth_cm, self.height_cm)


# --- Peticiones ---------------------------------------------------------------------------------


class CreateMoveRequest(_Strict):
    name: Name
    move_date: date | None = None


class UpdateMoveRequest(_Strict):
    name: Name | None = None
    move_date: date | None = None

    @model_validator(mode="after")
    def _check(self) -> "UpdateMoveRequest":
        _require_some_field(self)
        _no_explicit_null(self, "name")  # `move_date: null` sí es válido: borra la fecha
        return self

    def changes(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in self.model_fields_set}


class CreateRoomRequest(_Strict):
    name: Name
    room_type: RoomType


class UpdateRoomRequest(_Strict):
    name: Name | None = None
    room_type: RoomType | None = None

    @model_validator(mode="after")
    def _check(self) -> "UpdateRoomRequest":
        _require_some_field(self)
        _no_explicit_null(self, "name", "room_type")
        return self

    def changes(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in self.model_fields_set}


class AddItemRequest(_Strict):
    catalog_key: CatalogKey | None = None
    name: Name | None = None
    quantity: Quantity
    category: ItemCategory | None = None
    fragile: StrictBool | None = None
    boxable: StrictBool | None = None
    notes: Notes = ""
    unit_volume_m3: VolumeIn | None = None
    dimensions_cm: DimensionsIn | None = None


class UpdateItemRequest(_Strict):
    name: Name | None = None
    quantity: Quantity | None = None
    fragile: StrictBool | None = None
    boxable: StrictBool | None = None
    notes: Notes | None = None
    unit_volume_m3: VolumeIn | None = None
    dimensions_cm: DimensionsIn | None = None
    action: ItemAction | None = None
    catalog_key: CatalogKey | None = None

    @model_validator(mode="after")
    def _check(self) -> "UpdateItemRequest":
        _require_some_field(self)
        _no_explicit_null(self, "name", "quantity", "fragile", "boxable", "notes")
        if self.catalog_key is not None and self.action is not ItemAction.ASSIGN_CATALOG:
            raise ValueError("catalog_key solo se usa con la acción assign_catalog")
        if self.action is ItemAction.DISCARD and self.model_fields_set - {"action"}:
            raise ValueError("descartar no admite más campos")
        return self

    def changes(self) -> dict[str, Any]:
        out = {
            k: getattr(self, k)
            for k in self.model_fields_set
            if k not in ("action", "catalog_key", "dimensions_cm")
        }
        if self.dimensions_cm is not None:
            out["dimensions"] = self.dimensions_cm.to_domain()
        return out


class ProposalItemIn(_Strict):
    """Un objeto de la propuesta. Sin volúmenes: los calcula el backend (RN-2)."""

    catalog_key: CatalogKey | None = None
    name: Name
    quantity: Quantity
    category: ItemCategory | None = None
    approximate: StrictBool = False
    fragile: StrictBool | None = None
    boxable: StrictBool | None = None
    dimensions_cm: DimensionsIn | None = None
    notes: Notes = ""

    def to_domain(self) -> ProposalItem:
        return ProposalItem(
            catalog_key=self.catalog_key,
            name=self.name,
            quantity=self.quantity,
            category=self.category,
            approximate=self.approximate,
            fragile=self.fragile,
            boxable=self.boxable,
            dimensions=self.dimensions_cm.to_domain() if self.dimensions_cm else None,
            notes=self.notes,
        )


class ImportItemsRequest(_Strict):
    mode: ImportMode
    items: Annotated[list[ProposalItemIn], Field(max_length=MAX_IMPORT_ITEMS)]


# --- Respuestas ---------------------------------------------------------------------------------


def volume_2dp(value: Decimal) -> str:
    """Totales: 2 decimales (convención de las specs 01 y 02)."""
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def volume_exact(value: Decimal) -> str:
    """Volumen unitario: exacto (un libro mide 0,001 m³ y 2 decimales lo dejarían en 0,00)."""
    return format(value.normalize(), "f")


class MoveResponse(BaseModel):
    id: UUID
    name: str
    move_date: date | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_move(cls, move: Move) -> "MoveResponse":
        return cls(
            id=move.id,
            name=move.name,
            move_date=move.move_date,
            created_at=move.created_at,
            updated_at=move.updated_at,
        )


class RoomResponse(BaseModel):
    id: UUID
    move_id: UUID
    name: str
    room_type: RoomType
    position: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_room(cls, room: Room) -> "RoomResponse":
        return cls(
            id=room.id,
            move_id=room.move_id,
            name=room.name,
            room_type=room.room_type,
            position=room.position,
            created_at=room.created_at,
            updated_at=room.updated_at,
        )


class RoomCardResponse(RoomResponse):
    item_count: int
    total_volume_m3: str
    pending_review: int


class MoveDetailResponse(MoveResponse):
    rooms: list[RoomCardResponse]
    total_volume_m3: str
    pending_review: int

    @classmethod
    def from_detail(cls, detail: MoveDetail) -> "MoveDetailResponse":
        cards = [
            RoomCardResponse(
                **RoomResponse.from_room(room).model_dump(),
                item_count=summary.item_count,
                total_volume_m3=volume_2dp(summary.total_volume),
                pending_review=summary.pending_review,
            )
            for room, summary in detail.rooms
        ]
        total = sum((s.total_volume for _, s in detail.rooms), Decimal(0))
        base = MoveResponse.from_move(detail.move).model_dump()
        return cls(
            **base,
            rooms=cards,
            total_volume_m3=volume_2dp(total),
            pending_review=sum(s.pending_review for _, s in detail.rooms),
        )


class DimensionsOut(BaseModel):
    width_cm: str
    depth_cm: str
    height_cm: str


class ItemResponse(BaseModel):
    id: UUID
    room_id: UUID
    catalog_key: str | None
    catalog_key_obsolete: bool  # RN-15: la clave ya no existe en el catálogo actual
    name: str
    category: ItemCategory
    quantity: int
    approximate: bool
    unit_volume_m3: str | None
    total_volume_m3: str | None
    volume_source: str
    dimensions_cm: DimensionsOut | None
    fragile: bool
    boxable: bool
    source: str
    status: str
    notes: str
    catalog_snapshot_version: str | None
    edited: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_item(cls, item: RoomItem, obsolete: bool = False) -> "ItemResponse":
        dims = item.dimensions
        has_volume = item.unit_volume_m3 is not None
        return cls(
            id=item.id,
            room_id=item.room_id,
            catalog_key=item.catalog_key,
            catalog_key_obsolete=obsolete,
            name=item.name,
            category=item.category,
            quantity=item.quantity.value,
            approximate=item.quantity.approximate,
            unit_volume_m3=volume_exact(item.unit_volume_m3) if item.unit_volume_m3 else None,
            total_volume_m3=volume_2dp(item.total_volume) if has_volume else None,
            volume_source=item.volume_source.value,
            dimensions_cm=(
                DimensionsOut(
                    width_cm=volume_exact(dims.width_cm),
                    depth_cm=volume_exact(dims.depth_cm),
                    height_cm=volume_exact(dims.height_cm),
                )
                if dims
                else None
            ),
            fragile=item.fragile,
            boxable=item.boxable,
            source=item.source.value,
            status=item.status.value,
            notes=item.notes,
            catalog_snapshot_version=item.catalog_snapshot_version,
            edited=item.user_edited,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )


class CategoryGroupResponse(BaseModel):
    category: ItemCategory
    item_count: int
    total_volume_m3: str
    items: list[ItemResponse]


class RoomTotalsResponse(BaseModel):
    item_count: int
    total_volume_m3: str
    pending_review: int
    provisional_volume_m3: str  # volumen de los objetos pendientes de revisión


class RoomDetailResponse(RoomResponse):
    catalog_version: str
    groups: list[CategoryGroupResponse]
    totals: RoomTotalsResponse

    @classmethod
    def from_detail(cls, detail: RoomDetail) -> "RoomDetailResponse":
        groups: list[CategoryGroupResponse] = []
        for category in _GROUP_ORDER:  # orden estable
            members = [i for i in detail.items if i.category is category]
            if members:
                groups.append(
                    CategoryGroupResponse(
                        category=category,
                        item_count=len(members),
                        total_volume_m3=volume_2dp(
                            sum((m.total_volume for m in members), Decimal(0))
                        ),
                        items=[
                            ItemResponse.from_item(m, m.catalog_key in detail.obsolete_keys)
                            for m in members
                        ],
                    )
                )
        pending = [i for i in detail.items if i.is_provisional]
        return cls(
            **RoomResponse.from_room(detail.room).model_dump(),
            catalog_version=detail.catalog_version,
            groups=groups,
            totals=RoomTotalsResponse(
                item_count=len(detail.items),
                total_volume_m3=volume_2dp(sum((i.total_volume for i in detail.items), Decimal(0))),
                pending_review=len(pending),
                provisional_volume_m3=volume_2dp(
                    sum((i.total_volume for i in pending), Decimal(0))
                ),
            ),
        )


class ImportResponse(BaseModel):
    added: int
    replaced: int
    kept_edited: int
    warnings: list[str]
    # Ids de los objetos creados, en el MISMO orden que la propuesta (`item_ids[i]` es `items[i]`):
    # así el cliente puede resolver después los sin catalogar (PATCH) sin emparejar por nombre
    item_ids: list[UUID]

    @classmethod
    def from_result(cls, result: ImportResult) -> "ImportResponse":
        warnings = []
        if result.items_without_volume:
            warnings.append("ITEMS_WITHOUT_VOLUME")
        if result.volume_clamped:
            warnings.append("VOLUME_CLAMPED")
        return cls(
            added=result.outcome.added,
            replaced=result.outcome.replaced,
            kept_edited=result.outcome.kept_edited,
            warnings=warnings,
            item_ids=list(result.item_ids),
        )
