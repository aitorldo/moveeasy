"""Contrato de los puertos de lectura (spec 07b §4, D-B8), común a dobles en memoria y SQL.

Leídos como `MoveReader`/`RoomReader`/`ItemReader`, un recurso ajeno es indistinguible de uno
inexistente y el filtro por propietario va en la consulta."""

from uuid import uuid4

from moveeasy.application.ports import ItemReader, MoveReader, RoomReader
from tests.integration.persistence.inventory_helpers import make_item, make_move, make_room


async def exercise_reader_contract(moves, rooms, items, owner_a, owner_b) -> None:
    """`moves`, `rooms` e `items` son repositorios completos (para sembrar) que además cumplen los
    puertos de lectura; las comprobaciones se hacen a través de ellos como lectores."""
    move = make_move(owner_a, name="De A")
    await moves.add_with_limit(move, 5)
    room = await rooms.add_with_limit(make_room(owner_a, move.id), 30)
    item = make_item(owner_a, room.id, name="Silla de A")
    assert await items.add_with_limit(item, 100) is True

    move_reader: MoveReader = moves
    room_reader: RoomReader = rooms
    item_reader: ItemReader = items

    # El propietario lo ve todo
    assert (await move_reader.get(owner_a, move.id)).name == "De A"
    assert [m.id for m in await move_reader.list_by_owner(owner_a)] == [move.id]
    assert (await room_reader.get(owner_a, room.id)).id == room.id
    assert [r.id for r in await room_reader.list_by_move(owner_a, move.id)] == [room.id]
    (summary,) = await room_reader.summaries(owner_a, move.id)
    assert summary.room_id == room.id and summary.item_count == 1
    assert (await item_reader.get(owner_a, item.id)).name == "Silla de A"
    assert [i.id for i in await item_reader.list_by_room(owner_a, room.id)] == [item.id]
    assert [i.id for i in await item_reader.list_by_move(owner_a, move.id)] == [item.id]

    # Otro usuario: exactamente lo mismo que con ids inexistentes
    for stranger in (owner_b,):
        assert await move_reader.get(stranger, move.id) is None
        assert await move_reader.list_by_owner(stranger) == []
        assert await room_reader.get(stranger, room.id) is None
        assert await room_reader.list_by_move(stranger, move.id) == []
        assert await room_reader.summaries(stranger, move.id) == []
        assert await item_reader.get(stranger, item.id) is None
        assert await item_reader.list_by_room(stranger, room.id) == []
        assert await item_reader.list_by_move(stranger, move.id) == []
    missing = uuid4()
    assert await move_reader.get(owner_a, missing) is None
    assert await room_reader.get(owner_a, missing) is None
    assert await room_reader.list_by_move(owner_a, missing) == []
    assert await room_reader.summaries(owner_a, missing) == []
    assert await item_reader.get(owner_a, missing) is None
    assert await item_reader.list_by_room(owner_a, missing) == []
    assert await item_reader.list_by_move(owner_a, missing) == []
