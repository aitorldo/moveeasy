"""Repositorios de inventario en memoria. Replican el contrato de los puertos: filtran por
`owner_id`, aplican límites y la importación es todo o nada."""

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from uuid import UUID

from moveeasy.application.dto import ImportOutcome, RoomSummary
from moveeasy.application.errors import ResourceLimitReachedError
from moveeasy.application.ports import ItemRepository, MoveRepository, RoomRepository
from moveeasy.domain.enums import ImportMode, ItemSource, ItemStatus
from moveeasy.domain.inventory import Move, Room, RoomItem


class InMemoryInventory:
    """Estado compartido por los tres repositorios (como las tablas de una misma BD)."""

    def __init__(self) -> None:
        self.moves: dict[UUID, Move] = {}
        self.rooms: dict[UUID, Room] = {}
        self.items: dict[UUID, RoomItem] = {}

    def cascade_room(self, room_id: UUID) -> None:
        for item_id in [i.id for i in self.items.values() if i.room_id == room_id]:
            del self.items[item_id]


class InMemoryMoveRepository(MoveRepository):
    def __init__(self, db: InMemoryInventory) -> None:
        self.db = db

    async def add_with_limit(self, move: Move, max_moves: int) -> None:
        if sum(1 for m in self.db.moves.values() if m.owner_id == move.owner_id) >= max_moves:
            raise ResourceLimitReachedError("moves")
        self.db.moves[move.id] = move

    async def list_by_owner(self, owner_id: UUID) -> list[Move]:
        return [m for m in self.db.moves.values() if m.owner_id == owner_id]

    async def get(self, owner_id: UUID, move_id: UUID) -> Move | None:
        move = self.db.moves.get(move_id)
        return move if move and move.owner_id == owner_id else None

    async def save(self, move: Move) -> bool:
        if await self.get(move.owner_id, move.id) is None:
            return False
        self.db.moves[move.id] = move
        return True

    async def save_profile(self, move: Move) -> bool:
        current = await self.get(move.owner_id, move.id)
        if current is None:
            return False
        self.db.moves[move.id] = replace(
            current, move_date=move.move_date, profile=move.profile, updated_at=move.updated_at
        )
        return True

    async def delete(self, owner_id: UUID, move_id: UUID) -> bool:
        if await self.get(owner_id, move_id) is None:
            return False
        for room in [r for r in self.db.rooms.values() if r.move_id == move_id]:
            self.db.cascade_room(room.id)
            del self.db.rooms[room.id]
        del self.db.moves[move_id]
        return True


class InMemoryRoomRepository(RoomRepository):
    def __init__(self, db: InMemoryInventory) -> None:
        self.db = db

    async def add_with_limit(self, room: Room, max_rooms: int) -> Room | None:
        move = self.db.moves.get(room.move_id)
        if move is None or move.owner_id != room.owner_id:
            return None
        siblings = [r for r in self.db.rooms.values() if r.move_id == room.move_id]
        if len(siblings) >= max_rooms:
            raise ResourceLimitReachedError("rooms")
        stored = replace(room, position=len(siblings))
        self.db.rooms[room.id] = stored
        return stored

    async def list_by_move(self, owner_id: UUID, move_id: UUID) -> list[Room]:
        rooms = [
            r for r in self.db.rooms.values() if r.move_id == move_id and r.owner_id == owner_id
        ]
        return sorted(rooms, key=lambda r: r.position)

    async def get(self, owner_id: UUID, room_id: UUID) -> Room | None:
        room = self.db.rooms.get(room_id)
        return room if room and room.owner_id == owner_id else None

    async def save(self, room: Room) -> bool:
        if await self.get(room.owner_id, room.id) is None:
            return False
        self.db.rooms[room.id] = room
        return True

    async def delete(self, owner_id: UUID, room_id: UUID) -> bool:
        if await self.get(owner_id, room_id) is None:
            return False
        self.db.cascade_room(room_id)
        del self.db.rooms[room_id]
        return True

    async def summaries(self, owner_id: UUID, move_id: UUID) -> list[RoomSummary]:
        out = []
        for room in await self.list_by_move(owner_id, move_id):
            items = [i for i in self.db.items.values() if i.room_id == room.id]
            out.append(
                RoomSummary(
                    room.id,
                    len(items),
                    sum((i.total_volume for i in items), Decimal(0)),
                    sum(1 for i in items if i.status is ItemStatus.NEEDS_REVIEW),
                )
            )
        return out


class InMemoryItemRepository(ItemRepository):
    def __init__(self, db: InMemoryInventory) -> None:
        self.db = db
        self.imports = 0

    def _room_items(self, room_id: UUID) -> list[RoomItem]:
        return [i for i in self.db.items.values() if i.room_id == room_id]

    async def add_with_limit(self, item: RoomItem, max_items: int) -> bool:
        room = self.db.rooms.get(item.room_id)
        if room is None or room.owner_id != item.owner_id:
            return False
        if len(self._room_items(item.room_id)) >= max_items:
            raise ResourceLimitReachedError("items")
        self.db.items[item.id] = item
        return True

    async def import_items(
        self,
        owner_id: UUID,
        room_id: UUID,
        items: Sequence[RoomItem],
        mode: ImportMode,
        max_items: int,
    ) -> ImportOutcome | None:
        self.imports += 1
        room = self.db.rooms.get(room_id)
        if room is None or room.owner_id != owner_id:
            return None
        current = self._room_items(room_id)
        ai = [i for i in current if i.source is ItemSource.AI]
        replaced = [i for i in ai if not i.user_edited] if mode is ImportMode.REPLACE_AI else []
        kept = [i for i in ai if i.user_edited] if mode is ImportMode.REPLACE_AI else []
        if len(current) - len(replaced) + len(items) > max_items:
            raise ResourceLimitReachedError("items")  # nada se modificó
        for old in replaced:
            del self.db.items[old.id]
        for new in items:
            self.db.items[new.id] = new
        return ImportOutcome(len(items), len(replaced), len(kept))

    async def get(self, owner_id: UUID, item_id: UUID) -> RoomItem | None:
        item = self.db.items.get(item_id)
        return item if item and item.owner_id == owner_id else None

    async def list_by_room(self, owner_id: UUID, room_id: UUID) -> list[RoomItem]:
        return [i for i in self._room_items(room_id) if i.owner_id == owner_id]

    async def list_by_move(self, owner_id: UUID, move_id: UUID) -> list[RoomItem]:
        rooms = {r.id for r in self.db.rooms.values() if r.move_id == move_id}
        return [i for i in self.db.items.values() if i.room_id in rooms and i.owner_id == owner_id]

    async def save(self, item: RoomItem) -> bool:
        current = await self.get(item.owner_id, item.id)
        if current is None:
            return False
        # como el repositorio real: id, owner, room, source y created_at no cambian
        self.db.items[item.id] = replace(
            item,
            room_id=current.room_id,
            owner_id=current.owner_id,
            source=current.source,
            created_at=current.created_at,
        )
        return True

    async def delete(self, owner_id: UUID, item_id: UUID) -> bool:
        if await self.get(owner_id, item_id) is None:
            return False
        del self.db.items[item_id]
        return True
