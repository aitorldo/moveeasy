"""Repositorios de inventario contra Postgres real (spec 06 RN-9..RN-15, CA-4, CA-5, CA-9..CA-11).

Cada operación se prueba también CON OTRO USUARIO: un recurso ajeno es indistinguible de uno
inexistente (None / False) y no se modifica.
"""

import asyncio
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from moveeasy.application.errors import ResourceLimitReachedError, UserNotFoundError
from moveeasy.domain.enums import (
    ImportMode,
    ItemCategory,
    ItemSource,
    ItemStatus,
    RoomType,
    VolumeSource,
)
from moveeasy.domain.inventory import Dimensions, Quantity
from moveeasy.infrastructure.persistence.repositories import (
    SqlItemRepository,
    SqlMoveRepository,
    SqlRoomRepository,
    SqlUserRepository,
)
from tests.integration.persistence.inventory_helpers import (
    NOW,
    make_item,
    make_move,
    make_room,
    pending_item,
)

pytestmark = pytest.mark.anyio


@pytest.fixture
def moves(session_factory):
    return SqlMoveRepository(session_factory)


@pytest.fixture
def rooms(session_factory):
    return SqlRoomRepository(session_factory)


@pytest.fixture
def items(session_factory):
    return SqlItemRepository(session_factory)


@pytest.fixture
async def alice(session_factory, make_user):
    user = make_user("alice@example.com")
    await SqlUserRepository(session_factory).add(user)
    return user.id


@pytest.fixture
async def bob(session_factory, make_user):
    user = make_user("bob@example.com")
    await SqlUserRepository(session_factory).add(user)
    return user.id


@pytest.fixture
async def tree(alice, moves, rooms):
    """Mudanza y habitación de Alice."""
    move = make_move(alice)
    await moves.add_with_limit(move, 5)
    room = await rooms.add_with_limit(make_room(alice, move.id), 30)
    return move, room


# --- Mudanzas -----------------------------------------------------------------------------------


async def test_move_roundtrip_and_listing_in_creation_order(moves, alice):
    first = make_move(alice, name="Primera", move_date=date(2026, 12, 1))
    second = make_move(alice, name="Segunda", created_at=NOW.replace(minute=5))
    await moves.add_with_limit(first, 5)
    await moves.add_with_limit(second, 5)
    assert await moves.get(alice, first.id) == first
    assert [m.name for m in await moves.list_by_owner(alice)] == ["Primera", "Segunda"]


async def test_users_only_see_and_touch_their_own_moves(moves, alice, bob):
    mine = make_move(alice)
    await moves.add_with_limit(mine, 5)
    assert await moves.get(bob, mine.id) is None
    assert await moves.list_by_owner(bob) == []
    assert await moves.save(replace(mine, owner_id=bob, name="Robada")) is False
    assert await moves.delete(bob, mine.id) is False
    assert (await moves.get(alice, mine.id)).name == "Mudanza"  # intacta


async def test_move_save_updates_name_and_date(moves, alice):
    move = make_move(alice)
    await moves.add_with_limit(move, 5)
    changed = replace(
        move, name="Nueva", move_date=date(2027, 1, 2), updated_at=NOW.replace(hour=13)
    )
    assert await moves.save(changed) is True
    assert await moves.get(alice, move.id) == changed


async def test_move_limit_is_enforced_and_nothing_partial_is_saved(moves, alice):
    for _ in range(5):
        await moves.add_with_limit(make_move(alice), 5)
    with pytest.raises(ResourceLimitReachedError) as err:
        await moves.add_with_limit(make_move(alice), 5)
    assert err.value.resource == "moves"
    assert len(await moves.list_by_owner(alice)) == 5


async def test_move_limit_is_per_user(moves, alice, bob):
    for _ in range(5):
        await moves.add_with_limit(make_move(alice), 5)
    await moves.add_with_limit(make_move(bob), 5)  # el límite de Alice no afecta a Bob


async def test_concurrent_move_creation_never_exceeds_the_limit(moves, alice):
    results = await asyncio.gather(
        *(moves.add_with_limit(make_move(alice), 5) for _ in range(12)), return_exceptions=True
    )
    assert sum(1 for r in results if r is None) == 5
    assert all(isinstance(r, ResourceLimitReachedError) for r in results if r is not None)
    assert len(await moves.list_by_owner(alice)) == 5


async def test_creating_a_move_for_a_missing_user_is_user_not_found(moves):
    with pytest.raises(UserNotFoundError):
        await moves.add_with_limit(make_move(uuid4()), 5)


# --- Habitaciones -------------------------------------------------------------------------------


async def test_rooms_get_consecutive_positions_and_list_in_order(moves, rooms, alice):
    move = make_move(alice)
    await moves.add_with_limit(move, 5)
    created = [
        await rooms.add_with_limit(make_room(alice, move.id, name=f"H{n}"), 30) for n in range(3)
    ]
    assert [r.position for r in created] == [0, 1, 2]
    assert [r.name for r in await rooms.list_by_move(alice, move.id)] == ["H0", "H1", "H2"]


async def test_cannot_add_a_room_to_someone_elses_move(moves, rooms, alice, bob):
    move = make_move(alice)
    await moves.add_with_limit(move, 5)
    assert await rooms.add_with_limit(make_room(bob, move.id), 30) is None
    assert await rooms.add_with_limit(make_room(alice, uuid4()), 30) is None
    assert await rooms.list_by_move(alice, move.id) == []


async def test_rooms_are_isolated_between_users(tree, rooms, bob):
    _, room = tree
    assert await rooms.get(bob, room.id) is None
    assert await rooms.list_by_move(bob, room.move_id) == []
    assert await rooms.save(replace(room, owner_id=bob, name="X")) is False
    assert await rooms.delete(bob, room.id) is False
    assert await rooms.summaries(bob, room.move_id) == []
    assert (await rooms.get(room.owner_id, room.id)).name == "Salón"


async def test_room_save_updates_name_and_type(tree, rooms):
    _, room = tree
    changed = replace(room, name="Despacho", room_type=RoomType.DESPACHO)
    assert await rooms.save(changed) is True
    stored = await rooms.get(room.owner_id, room.id)
    assert (stored.name, stored.room_type, stored.position) == ("Despacho", RoomType.DESPACHO, 0)


async def test_room_limit_is_per_move_and_atomic(moves, rooms, alice):
    move, other = make_move(alice), make_move(alice)
    await moves.add_with_limit(move, 5)
    await moves.add_with_limit(other, 5)
    for _ in range(3):
        await rooms.add_with_limit(make_room(alice, move.id), 3)
    with pytest.raises(ResourceLimitReachedError) as err:
        await rooms.add_with_limit(make_room(alice, move.id), 3)
    assert err.value.resource == "rooms"
    assert await rooms.add_with_limit(make_room(alice, other.id), 3) is not None
    results = await asyncio.gather(
        *(rooms.add_with_limit(make_room(alice, other.id), 6) for _ in range(10)),
        return_exceptions=True,
    )
    assert len(await rooms.list_by_move(alice, other.id)) == 6
    assert sum(isinstance(r, ResourceLimitReachedError) for r in results) == 5


# --- Objetos ------------------------------------------------------------------------------------


async def test_item_roundtrip_keeps_every_field_including_the_snapshot(tree, items):
    _, room = tree
    item = make_item(
        room.owner_id,
        room.id,
        catalog_key="libros_estanteria",
        category=ItemCategory.LIBROS,
        name="Libros <b>del salón</b>",
        quantity=Quantity(90, approximate=True),
        unit_volume_m3=Decimal("0.001"),
        fragile=True,
        boxable=True,
        source=ItemSource.AI,
        notes="línea 1\nlínea 2",
        catalog_snapshot_version="2.0.0",
    )
    assert await items.add_with_limit(item, 300) is True
    assert await items.get(room.owner_id, item.id) == item


async def test_custom_item_with_dimensions_roundtrip(tree, items):
    _, room = tree
    item = make_item(
        room.owner_id,
        room.id,
        catalog_key=None,
        category=ItemCategory.OTRO,
        unit_volume_m3=Decimal("0.2"),
        volume_source=VolumeSource.USER,
        dimensions=Dimensions(Decimal("100"), Decimal("50.5"), Decimal("40")),
        catalog_snapshot_version=None,
    )
    await items.add_with_limit(item, 300)
    stored = await items.get(room.owner_id, item.id)
    assert stored == item and stored.dimensions.depth_cm == Decimal("50.5")


async def test_pending_item_without_volume_roundtrip(tree, items):
    _, room = tree
    item = pending_item(room.owner_id, room.id)
    await items.add_with_limit(item, 300)
    stored = await items.get(room.owner_id, item.id)
    assert stored.unit_volume_m3 is None and stored.is_provisional


async def test_adding_an_item_to_a_missing_or_foreign_room_returns_false(tree, items, bob):
    _, room = tree
    assert await items.add_with_limit(make_item(bob, room.id), 300) is False
    assert await items.add_with_limit(make_item(room.owner_id, uuid4()), 300) is False


async def test_items_are_isolated_between_users(tree, items, bob):
    move, room = tree
    item = make_item(room.owner_id, room.id)
    await items.add_with_limit(item, 300)
    assert await items.get(bob, item.id) is None
    assert await items.list_by_room(bob, room.id) == []
    assert await items.list_by_move(bob, move.id) == []
    assert await items.save(replace(item, owner_id=bob, name="Robado")) is False
    assert await items.delete(bob, item.id) is False
    assert (await items.get(room.owner_id, item.id)).name == "Silla"


async def test_save_changes_editable_fields_but_never_source_owner_room_or_created_at(
    tree, items, bob
):
    move, room = tree
    item = make_item(room.owner_id, room.id, source=ItemSource.AI)
    await items.add_with_limit(item, 300)
    other_room = uuid4()
    forged = replace(
        item,
        name="Editada",
        quantity=Quantity(7, approximate=False),
        fragile=True,
        user_edited=True,
        source=ItemSource.MANUAL,  # intento de cambiar el origen
        room_id=other_room,  # intento de mover a otra habitación
        created_at=NOW.replace(year=2020),
        updated_at=NOW.replace(hour=15),
    )
    assert await items.save(forged) is True
    stored = await items.get(room.owner_id, item.id)
    assert (stored.name, stored.quantity.value, stored.fragile, stored.user_edited) == (
        "Editada",
        7,
        True,
        True,
    )
    assert stored.source is ItemSource.AI and stored.room_id == room.id
    assert stored.created_at == NOW and stored.updated_at == NOW.replace(hour=15)


async def test_list_by_move_returns_all_rooms_items_in_room_order(moves, rooms, items, alice):
    move = make_move(alice)
    await moves.add_with_limit(move, 5)
    r1 = await rooms.add_with_limit(make_room(alice, move.id, name="A"), 30)
    r2 = await rooms.add_with_limit(make_room(alice, move.id, name="B"), 30)
    await items.add_with_limit(make_item(alice, r2.id, name="en B"), 300)
    await items.add_with_limit(make_item(alice, r1.id, name="en A"), 300)
    assert [i.name for i in await items.list_by_move(alice, move.id)] == ["en A", "en B"]


async def test_item_limit_per_room(tree, items):
    _, room = tree
    for _ in range(3):
        await items.add_with_limit(make_item(room.owner_id, room.id), 3)
    with pytest.raises(ResourceLimitReachedError) as err:
        await items.add_with_limit(make_item(room.owner_id, room.id), 3)
    assert err.value.resource == "items"


async def test_concurrent_item_creation_never_exceeds_the_limit(tree, items):
    _, room = tree
    results = await asyncio.gather(
        *(items.add_with_limit(make_item(room.owner_id, room.id), 4) for _ in range(10)),
        return_exceptions=True,
    )
    assert len(await items.list_by_room(room.owner_id, room.id)) == 4
    assert sum(isinstance(r, ResourceLimitReachedError) for r in results) == 6


async def test_delete_item(tree, items):
    _, room = tree
    item = make_item(room.owner_id, room.id)
    await items.add_with_limit(item, 300)
    assert await items.delete(room.owner_id, item.id) is True
    assert await items.delete(room.owner_id, item.id) is False


# --- Resumen de habitaciones --------------------------------------------------------------------


async def test_room_summaries_count_items_volume_and_pending(moves, rooms, items, alice):
    move = make_move(alice)
    await moves.add_with_limit(move, 5)
    full = await rooms.add_with_limit(make_room(alice, move.id, name="Con cosas"), 30)
    empty = await rooms.add_with_limit(make_room(alice, move.id, name="Vacía"), 30)
    await items.add_with_limit(make_item(alice, full.id), 300)  # 2 × 0,20
    await items.add_with_limit(
        make_item(alice, full.id, unit_volume_m3=Decimal("0.5"), quantity=Quantity(1, False)), 300
    )
    await items.add_with_limit(pending_item(alice, full.id), 300)
    summary = {s.room_id: s for s in await rooms.summaries(alice, move.id)}
    assert (summary[full.id].item_count, summary[full.id].pending_review) == (3, 1)
    assert summary[full.id].total_volume == Decimal("0.9")
    assert (summary[empty.id].item_count, summary[empty.id].total_volume) == (0, Decimal(0))
    assert list(summary) == [full.id, empty.id]  # orden de habitaciones


# --- Importación atómica (RN-9, RN-10, CA-5, CA-10) ---------------------------------------------


def ai(owner, room, name, **kw):
    return make_item(owner, room, name=name, source=ItemSource.AI, **kw)


async def test_import_add_mode_only_adds(tree, items):
    _, room = tree
    await items.add_with_limit(ai(room.owner_id, room.id, "vieja"), 300)
    proposal = [ai(room.owner_id, room.id, "n1"), ai(room.owner_id, room.id, "n2")]
    outcome = await items.import_items(room.owner_id, room.id, proposal, ImportMode.ADD, 300)
    assert (outcome.added, outcome.replaced, outcome.kept_edited) == (2, 0, 0)
    names = {i.name for i in await items.list_by_room(room.owner_id, room.id)}
    assert names == {"vieja", "n1", "n2"}


async def test_import_replace_ai_keeps_user_edited_items(tree, items):
    """test_import_replace_ai_keeps_user_edited_items (RN-9, RN-10, CA-5)."""
    _, room = tree
    owner = room.owner_id
    await items.add_with_limit(ai(owner, room.id, "ia sin editar"), 300)
    await items.add_with_limit(ai(owner, room.id, "ia editada", user_edited=True), 300)
    await items.add_with_limit(make_item(owner, room.id, name="manual"), 300)
    outcome = await items.import_items(
        owner, room.id, [ai(owner, room.id, "propuesta")], ImportMode.REPLACE_AI, 300
    )
    assert (outcome.added, outcome.replaced, outcome.kept_edited) == (1, 1, 1)
    names = {i.name for i in await items.list_by_room(owner, room.id)}
    assert names == {"ia editada", "manual", "propuesta"}


async def test_import_is_atomic_when_the_limit_is_reached(tree, items):
    """test_import_is_atomic_when_limit_reached (CA-10): ni el borrado ni las altas se guardan."""
    _, room = tree
    owner = room.owner_id
    for n in range(3):
        await items.add_with_limit(ai(owner, room.id, f"ia{n}"), 5)
    before = {i.id for i in await items.list_by_room(owner, room.id)}
    proposal = [
        ai(owner, room.id, f"p{n}") for n in range(4)
    ]  # 0 ia editadas → 3 borradas + 4 = 4 ≤ 5
    # con REPLACE_AI caben (3 borradas + 4 nuevas = 4 ≤ 5); con ADD (3 + 4 = 7 > 5) no
    with pytest.raises(ResourceLimitReachedError):
        await items.import_items(owner, room.id, proposal, ImportMode.ADD, 5)
    assert {i.id for i in await items.list_by_room(owner, room.id)} == before
    with pytest.raises(ResourceLimitReachedError):
        await items.import_items(
            owner,
            room.id,
            [ai(owner, room.id, f"q{n}") for n in range(6)],
            ImportMode.REPLACE_AI,
            5,
        )
    assert {i.id for i in await items.list_by_room(owner, room.id)} == before  # el borrado revirtió


async def test_replace_ai_counts_the_limit_after_removing_replaced_items(tree, items):
    _, room = tree
    owner = room.owner_id
    for n in range(3):
        await items.add_with_limit(ai(owner, room.id, f"ia{n}"), 5)
    proposal = [ai(owner, room.id, f"p{n}") for n in range(5)]
    outcome = await items.import_items(owner, room.id, proposal, ImportMode.REPLACE_AI, 5)
    assert (outcome.added, outcome.replaced) == (5, 3)
    assert len(await items.list_by_room(owner, room.id)) == 5


async def test_import_into_a_foreign_or_missing_room_returns_none(tree, items, bob):
    _, room = tree
    foreign = [make_item(bob, room.id)]
    assert await items.import_items(bob, room.id, foreign, ImportMode.ADD, 300) is None
    assert await items.import_items(room.owner_id, uuid4(), [], ImportMode.ADD, 300) is None
    assert await items.list_by_room(room.owner_id, room.id) == []


async def test_import_rejects_items_for_another_owner_or_room(tree, items, bob):
    _, room = tree
    with pytest.raises(ValueError, match="no pertenecen"):
        await items.import_items(
            room.owner_id, room.id, [make_item(bob, room.id)], ImportMode.ADD, 300
        )
    with pytest.raises(ValueError, match="no pertenecen"):
        await items.import_items(
            room.owner_id, room.id, [make_item(room.owner_id, uuid4())], ImportMode.ADD, 300
        )


async def test_import_empty_proposal_in_replace_mode_just_removes_unedited_ai(tree, items):
    _, room = tree
    await items.add_with_limit(ai(room.owner_id, room.id, "ia"), 300)
    outcome = await items.import_items(room.owner_id, room.id, [], ImportMode.REPLACE_AI, 300)
    assert (outcome.added, outcome.replaced) == (0, 1)


async def test_saved_item_keeps_its_volume_whatever_the_catalog_says(tree, items):
    """test_saved_item_keeps_volume_after_catalog_change (RN-15): el repositorio no consulta el
    catálogo; el objeto conserva su copia del volumen y la versión con que se guardó."""
    _, room = tree
    item = make_item(
        room.owner_id,
        room.id,
        catalog_key="clave_que_ya_no_existe",
        unit_volume_m3=Decimal("0.3"),
        catalog_snapshot_version="1.0.0",
    )
    await items.add_with_limit(item, 300)
    stored = await items.get(room.owner_id, item.id)
    assert (stored.unit_volume_m3, stored.catalog_snapshot_version) == (Decimal("0.3"), "1.0.0")
    assert stored.status is ItemStatus.CONFIRMED


# --- Cascada desde los repositorios (RN-14, CA-11) ----------------------------------------------


async def test_cascade_delete_move_room_and_account(
    session_factory, moves, rooms, items, alice, bob
):
    """test_cascade_delete_move_room_and_account."""
    users = SqlUserRepository(session_factory)

    async def build(owner):
        move = make_move(owner)
        await moves.add_with_limit(move, 5)
        room = await rooms.add_with_limit(make_room(owner, move.id), 30)
        await items.add_with_limit(make_item(owner, room.id), 300)
        return move, room

    move_a, room_a = await build(alice)
    move_b, room_b = await build(bob)
    # 1) borrar una habitación borra sus objetos
    assert await rooms.delete(alice, room_a.id) is True
    assert await items.list_by_room(alice, room_a.id) == []
    assert await moves.get(alice, move_a.id) is not None
    # 2) borrar una mudanza borra habitaciones y objetos
    room_a2 = await rooms.add_with_limit(make_room(alice, move_a.id), 30)
    await items.add_with_limit(make_item(alice, room_a2.id), 300)
    assert await moves.delete(alice, move_a.id) is True
    assert await rooms.get(alice, room_a2.id) is None
    assert await items.list_by_room(alice, room_a2.id) == []
    # 3) borrar la cuenta borra todo su inventario y no toca el de otros
    move_a3 = make_move(alice)
    await moves.add_with_limit(move_a3, 5)
    assert await users.delete(alice) is True
    assert await moves.list_by_owner(alice) == []
    assert len(await items.list_by_room(bob, room_b.id)) == 1
    assert await moves.get(bob, move_b.id) is not None


# --- Puertos de lectura del asistente (spec 07b, D-B8) -------------------------------------------


async def test_the_sql_repositories_honour_the_reader_contract(moves, rooms, items, alice, bob):
    from tests.unit.application.readers_contract import exercise_reader_contract

    await exercise_reader_contract(moves, rooms, items, alice, bob)


# --- La actividad sobre el contenido actualiza `moves.updated_at` (spec 12, R5.12) -----------
# «Modificada más recientemente» = actividad: renombrar/fecha ya lo hacía UpdateMove; ahora también
# crear, editar y borrar habitaciones u objetos, e importar una propuesta. Nunca retrocede.

LATER = NOW + timedelta(days=1)


async def _stamp(moves, owner, move_id):
    return (await moves.get(owner, move_id)).updated_at


async def test_adding_a_room_touches_its_move(alice, moves, rooms):
    move = make_move(alice)
    await moves.add_with_limit(move, 5)
    assert await _stamp(moves, alice, move.id) == NOW
    await rooms.add_with_limit(make_room(alice, move.id, created_at=LATER, updated_at=LATER), 30)
    assert await _stamp(moves, alice, move.id) == LATER


async def test_renaming_a_room_touches_its_move(tree, moves, rooms):
    move, room = tree
    await rooms.save(replace(room, name="Otro nombre", updated_at=LATER))
    assert await _stamp(moves, move.owner_id, move.id) == LATER


async def test_deleting_a_room_touches_its_move(tree, moves, rooms):
    move, room = tree
    assert await rooms.delete(move.owner_id, room.id) is True
    assert await _stamp(moves, move.owner_id, move.id) > NOW


async def test_adding_an_item_touches_the_move_of_its_room(tree, moves, items):
    move, room = tree
    await items.add_with_limit(
        make_item(move.owner_id, room.id, created_at=LATER, updated_at=LATER), 300
    )
    assert await _stamp(moves, move.owner_id, move.id) == LATER


async def test_importing_a_proposal_touches_the_move(tree, moves, items):
    move, room = tree
    proposal = [make_item(move.owner_id, room.id, source=ItemSource.AI, updated_at=LATER)]
    outcome = await items.import_items(move.owner_id, room.id, proposal, ImportMode.ADD, 300)
    assert outcome.added == 1
    assert await _stamp(moves, move.owner_id, move.id) >= LATER


async def test_editing_and_deleting_an_item_touch_the_move(tree, moves, items):
    move, room = tree
    item = make_item(move.owner_id, room.id)
    await items.add_with_limit(item, 300)
    await items.save(replace(item, notes="cambiada", updated_at=LATER))
    assert await _stamp(moves, move.owner_id, move.id) == LATER
    assert await items.delete(move.owner_id, item.id) is True
    assert await _stamp(moves, move.owner_id, move.id) > LATER  # el borrado usa la hora real


async def test_the_move_timestamp_never_goes_backwards(tree, moves, items):
    move, room = tree
    await items.add_with_limit(make_item(move.owner_id, room.id, updated_at=LATER), 300)
    older = make_item(move.owner_id, room.id, updated_at=NOW)  # una escritura con hora anterior
    await items.add_with_limit(older, 300)
    assert await _stamp(moves, move.owner_id, move.id) == LATER


async def test_a_foreign_or_failed_operation_does_not_touch_the_move(
    tree, moves, rooms, items, bob
):
    move, room = tree
    # otro usuario no puede borrar la habitación (False) ni añadir objetos a ella (False)
    assert await rooms.delete(bob, room.id) is False
    assert await items.add_with_limit(make_item(bob, room.id, updated_at=LATER), 300) is False
    assert await _stamp(moves, move.owner_id, move.id) == NOW


async def test_a_rolled_back_item_creation_does_not_touch_the_move(tree, moves, items):
    move, room = tree
    await items.add_with_limit(make_item(move.owner_id, room.id), 1)
    with pytest.raises(ResourceLimitReachedError):
        await items.add_with_limit(make_item(move.owner_id, room.id, updated_at=LATER), 1)
    # el primero ya había tocado la mudanza con NOW; el rechazado (transacción revertida) no
    assert await _stamp(moves, move.owner_id, move.id) == NOW
