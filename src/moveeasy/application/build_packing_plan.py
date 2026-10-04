"""Spec 06 §7: `GET /moves/{id}/packing-plan`. Se calcula bajo demanda a partir del inventario
guardado y no se persiste (el plan quedaría obsoleto al editar el inventario)."""

from dataclasses import dataclass
from uuid import UUID

from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.application.ports import (
    CatalogRepository,
    ItemRepository,
    MoveRepository,
    PackingRulesRepository,
    RoomRepository,
)
from moveeasy.domain.catalog import Catalog
from moveeasy.domain.enums import ContentLevel, VolumeSource
from moveeasy.domain.inventory import Room, RoomItem
from moveeasy.domain.plan_calculator import (
    DetailedPlan,
    PlanCalculator,
    PlanItem,
    PlanRoom,
    empty_plan,
)


@dataclass(frozen=True)
class PackingPlanView:
    plan: DetailedPlan
    omitted_rooms: tuple[Room, ...]  # habitaciones sin objetos: el plan las omite y lo indica


class BuildPackingPlan:
    def __init__(
        self,
        moves: MoveRepository,
        rooms: RoomRepository,
        items: ItemRepository,
        catalog: CatalogRepository,
        rules: PackingRulesRepository,
        *,
        max_boxes: int,
        calculator: PlanCalculator | None = None,
    ) -> None:
        self._moves, self._rooms, self._items = moves, rooms, items
        self._catalog, self._rules = catalog, rules
        self._max_boxes = max_boxes
        self._calculator = calculator or PlanCalculator()

    async def execute(
        self,
        owner_id: UUID,
        move_id: UUID,
        room_id: UUID | None = None,
        content_level: ContentLevel = ContentLevel.NORMAL,
    ) -> PackingPlanView:
        if await self._moves.get(owner_id, move_id) is None:
            raise ResourceNotFoundError
        rooms = await self._rooms.list_by_move(owner_id, move_id)
        if room_id is not None:
            rooms = [r for r in rooms if r.id == room_id]
            if not rooms:  # no existe, o es de otra mudanza u otro usuario: igual de 404
                raise ResourceNotFoundError
        by_room: dict[UUID, list[RoomItem]] = {}
        for item in await self._items.list_by_move(owner_id, move_id):
            by_room.setdefault(item.room_id, []).append(item)

        catalog, rules = self._catalog.get_catalog(), self._rules.get_rules()
        plan_rooms = [
            PlanRoom(
                str(r.id), r.name, r.room_type, tuple(_plan_item(i, catalog) for i in by_room[r.id])
            )
            for r in rooms
            if by_room.get(r.id)
        ]
        omitted = tuple(r for r in rooms if not by_room.get(r.id))
        if not plan_rooms:
            return PackingPlanView(empty_plan(content_level, rules, catalog.version), omitted)
        plan = self._calculator.calculate(
            plan_rooms, content_level, rules, catalog.version, max_boxes=self._max_boxes
        )
        return PackingPlanView(plan, omitted)


def _plan_item(item: RoomItem, catalog: Catalog) -> PlanItem:
    # La preferencia de caja sale del catálogo ACTUAL (el plan no se persiste); si la clave ya no
    # existe, se usa la que corresponda a la categoría del objeto
    key = item.catalog_key
    entry = catalog.get(key) if key is not None and key in catalog else None
    return PlanItem(
        item_id=str(item.id),
        catalog_key=item.catalog_key,
        name=item.name,
        quantity=item.quantity.value,
        unit_volume=item.unit_volume_m3,
        category=item.category,
        fragile=item.fragile,
        boxable=item.boxable,
        provisional=item.is_provisional,
        is_estimated=item.volume_source is VolumeSource.MODEL_ESTIMATE,
        preferred_box=entry.preferred_box if entry else None,
    )
