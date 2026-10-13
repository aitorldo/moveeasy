"""Inventario en memoria (spec 07b §10.5): para evaluar las herramientas del asistente con un mundo
de datos conocido, SIN base de datos ni datos de nadie. Replica el contrato de los puertos (filtra
por propietario; recurso ajeno = inexistente). Solo para evaluación manual."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from uuid import UUID

from moveeasy.application.dto import ImportOutcome, RoomSummary
from moveeasy.application.errors import ResourceLimitReachedError
from moveeasy.application.ports import ItemRepository, MoveRepository, RoomRepository
from moveeasy.domain.enums import ImportMode, ItemStatus
from moveeasy.domain.inventory import Move, Room, RoomItem


@dataclass
class MemoryInventory:
    moves: dict[UUID, Move] = field(default_factory=dict)
    rooms: dict[UUID, Room] = field(default_factory=dict)
    items: dict[UUID, RoomItem] = field(default_factory=dict)


class MemoryMoveRepository(MoveRepository):
    def __init__(self, db: MemoryInventory) -> None:
        self._db = db

    async def add_with_limit(self, move: Move, max_moves: int) -> None:
        if sum(1 for m in self._db.moves.values() if m.owner_id == move.owner_id) >= max_moves:
            raise ResourceLimitReachedError("moves")
        self._db.moves[move.id] = move

    async def list_by_owner(self, owner_id: UUID) -> list[Move]:
        return [m for m in self._db.moves.values() if m.owner_id == owner_id]

    async def get(self, owner_id: UUID, move_id: UUID) -> Move | None:
        move = self._db.moves.get(move_id)
        return move if move and move.owner_id == owner_id else None

    async def save(self, move: Move) -> bool:
        if await self.get(move.owner_id, move.id) is None:
            return False
        self._db.moves[move.id] = move
        return True

    async def save_profile(self, move: Move) -> bool:
        current = await self.get(move.owner_id, move.id)
        if current is None:
            return False
        self._db.moves[move.id] = replace(
            current, move_date=move.move_date, profile=move.profile, updated_at=move.updated_at
        )
        return True

    async def delete(self, owner_id: UUID, move_id: UUID) -> bool:
        if await self.get(owner_id, move_id) is None:
            return False
        del self._db.moves[move_id]
        return True


class MemoryRoomRepository(RoomRepository):
    def __init__(self, db: MemoryInventory) -> None:
        self._db = db

    async def add_with_limit(self, room: Room, max_rooms: int) -> Room | None:
        move = self._db.moves.get(room.move_id)
        if move is None or move.owner_id != room.owner_id:
            return None
        siblings = [r for r in self._db.rooms.values() if r.move_id == room.move_id]
        if len(siblings) >= max_rooms:
            raise ResourceLimitReachedError("rooms")
        stored = replace(room, position=len(siblings))
        self._db.rooms[room.id] = stored
        return stored

    async def list_by_move(self, owner_id: UUID, move_id: UUID) -> list[Room]:
        rooms = [
            r for r in self._db.rooms.values() if r.move_id == move_id and r.owner_id == owner_id
        ]
        return sorted(rooms, key=lambda r: r.position)

    async def get(self, owner_id: UUID, room_id: UUID) -> Room | None:
        room = self._db.rooms.get(room_id)
        return room if room and room.owner_id == owner_id else None

    async def save(self, room: Room) -> bool:
        if await self.get(room.owner_id, room.id) is None:
            return False
        self._db.rooms[room.id] = room
        return True

    async def delete(self, owner_id: UUID, room_id: UUID) -> bool:
        if await self.get(owner_id, room_id) is None:
            return False
        del self._db.rooms[room_id]
        return True

    async def summaries(self, owner_id: UUID, move_id: UUID) -> list[RoomSummary]:
        out = []
        for room in await self.list_by_move(owner_id, move_id):
            items = [i for i in self._db.items.values() if i.room_id == room.id]
            out.append(
                RoomSummary(
                    room.id,
                    len(items),
                    sum((i.total_volume for i in items), Decimal(0)),
                    sum(1 for i in items if i.status is ItemStatus.NEEDS_REVIEW),
                )
            )
        return out


class MemoryItemRepository(ItemRepository):
    def __init__(self, db: MemoryInventory) -> None:
        self._db = db

    async def add_with_limit(self, item: RoomItem, max_items: int) -> bool:
        room = self._db.rooms.get(item.room_id)
        if room is None or room.owner_id != item.owner_id:
            return False
        if sum(1 for i in self._db.items.values() if i.room_id == item.room_id) >= max_items:
            raise ResourceLimitReachedError("items")
        self._db.items[item.id] = item
        return True

    async def import_items(
        self,
        owner_id: UUID,
        room_id: UUID,
        items: Sequence[RoomItem],
        mode: ImportMode,
        max_items: int,
    ) -> ImportOutcome | None:
        raise NotImplementedError("el inventario de evaluación solo se siembra con add_with_limit")

    async def get(self, owner_id: UUID, item_id: UUID) -> RoomItem | None:
        item = self._db.items.get(item_id)
        return item if item and item.owner_id == owner_id else None

    async def list_by_room(self, owner_id: UUID, room_id: UUID) -> list[RoomItem]:
        return [
            i for i in self._db.items.values() if i.room_id == room_id and i.owner_id == owner_id
        ]

    async def list_by_move(self, owner_id: UUID, move_id: UUID) -> list[RoomItem]:
        rooms = {r.id for r in self._db.rooms.values() if r.move_id == move_id}
        return [i for i in self._db.items.values() if i.room_id in rooms and i.owner_id == owner_id]

    async def save(self, item: RoomItem) -> bool:
        if await self.get(item.owner_id, item.id) is None:
            return False
        self._db.items[item.id] = item
        return True

    async def delete(self, owner_id: UUID, item_id: UUID) -> bool:
        if await self.get(owner_id, item_id) is None:
            return False
        del self._db.items[item_id]
        return True
