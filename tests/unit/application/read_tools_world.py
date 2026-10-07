"""Un «mundo» en memoria para probar las herramientas de lectura: dos usuarios y sus datos."""

from dataclasses import dataclass, field
from datetime import timedelta
from uuid import UUID

from moveeasy.application.assistant.read_tools.support import ToolLimits
from moveeasy.application.assistant.tools import ToolContext
from moveeasy.domain.inventory import Move, Room, RoomItem
from tests.integration.persistence.inventory_helpers import (
    NOW,
    make_item,
    make_move,
    make_room,
    pending_item,
)
from tests.unit.application.inventory_fakes import (
    InMemoryInventory,
    InMemoryItemRepository,
    InMemoryMoveRepository,
    InMemoryRoomRepository,
)

ALICE = UUID(int=0xA11CE)
BOB = UUID(int=0xB0B)


@dataclass
class World:
    db: InMemoryInventory = field(default_factory=InMemoryInventory)

    def __post_init__(self) -> None:
        self.moves = InMemoryMoveRepository(self.db)
        self.rooms = InMemoryRoomRepository(self.db)
        self.items = InMemoryItemRepository(self.db)

    async def move(self, owner: UUID = ALICE, *, newer_by_days: int = 0, **kw) -> Move:
        move = make_move(owner, updated_at=NOW + timedelta(days=newer_by_days), **kw)
        await self.moves.add_with_limit(move, 5)
        return move

    async def room(self, move: Move, name: str = "Salón", **kw) -> Room:
        room = await self.rooms.add_with_limit(
            make_room(move.owner_id, move.id, name=name, **kw), 30
        )
        assert room is not None
        return room

    async def item(self, room: Room, **kw) -> RoomItem:
        item = make_item(room.owner_id, room.id, **kw)
        assert await self.items.add_with_limit(item, 1000) is True
        return item

    async def pending(self, room: Room, **kw) -> RoomItem:
        item = pending_item(room.owner_id, room.id, **kw)
        assert await self.items.add_with_limit(item, 1000) is True
        return item


def context(user: UUID = ALICE, default_move_id: UUID | None = None) -> ToolContext:
    return ToolContext(user, "req-test", default_move_id=default_move_id)


LIMITS = ToolLimits(max_items=50, max_result_chars=6000)
