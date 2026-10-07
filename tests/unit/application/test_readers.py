"""Puertos de lectura del asistente (spec 07b §4, D-B8): forma del puerto y contrato."""

import inspect
from uuid import uuid4

import pytest

from moveeasy.application.ports import (
    ItemReader,
    ItemRepository,
    MoveReader,
    MoveRepository,
    RoomReader,
    RoomRepository,
)
from moveeasy.infrastructure.persistence.repositories import (
    SqlItemRepository,
    SqlMoveRepository,
    SqlRoomRepository,
)
from tests.unit.application.inventory_fakes import (
    InMemoryInventory,
    InMemoryItemRepository,
    InMemoryMoveRepository,
    InMemoryRoomRepository,
)
from tests.unit.application.readers_contract import exercise_reader_contract

pytestmark = pytest.mark.anyio

READERS = {
    MoveReader: {"list_by_owner", "get"},
    RoomReader: {"list_by_move", "get", "summaries"},
    ItemReader: {"get", "list_by_room", "list_by_move"},
}
WRITE_WORDS = ("add", "save", "delete", "import", "set", "update", "remove", "create")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.parametrize(("reader", "methods"), READERS.items())
def test_a_reader_only_declares_read_methods(reader, methods):
    assert set(reader.__abstractmethods__) == methods
    for name in methods:
        assert not any(word in name for word in WRITE_WORDS), name


@pytest.mark.parametrize(("reader", "methods"), READERS.items())
def test_every_reader_method_takes_the_owner_first(reader, methods):
    for name in methods:
        params = list(inspect.signature(getattr(reader, name)).parameters)
        assert params[1] == "owner_id", (reader.__name__, name)


@pytest.mark.parametrize(
    ("repository", "reader", "sql"),
    [
        (MoveRepository, MoveReader, SqlMoveRepository),
        (RoomRepository, RoomReader, SqlRoomRepository),
        (ItemRepository, ItemReader, SqlItemRepository),
    ],
)
def test_the_repositories_are_also_readers_and_keep_all_their_methods(repository, reader, sql):
    assert issubclass(repository, reader) and issubclass(sql, reader)
    assert set(reader.__abstractmethods__) <= set(repository.__abstractmethods__)
    assert len(repository.__abstractmethods__) > len(reader.__abstractmethods__)  # + escritura


async def test_the_in_memory_doubles_honour_the_reader_contract():
    db = InMemoryInventory()
    await exercise_reader_contract(
        InMemoryMoveRepository(db),
        InMemoryRoomRepository(db),
        InMemoryItemRepository(db),
        uuid4(),
        uuid4(),
    )
