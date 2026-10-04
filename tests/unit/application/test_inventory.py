"""Spec 06 §4, RN-1..RN-15: casos de uso del inventario, con repositorios en memoria y el catálogo
real. Cada operación se prueba también con OTRO usuario (404)."""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from moveeasy.application.errors import (
    CatalogKeyUnknownError,
    ItemNotResolvableError,
    ResourceLimitReachedError,
    ResourceNotFoundError,
)
from moveeasy.application.inventory import (
    AddItem,
    AddItemCommand,
    CreateMove,
    CreateRoom,
    DeleteItem,
    DeleteMove,
    DeleteRoom,
    GetMove,
    GetRoomDetail,
    ImportAnalysisProposal,
    InventoryLimits,
    ItemAction,
    ListMoves,
    ProposalItem,
    UpdateItem,
    UpdateItemCommand,
    UpdateMove,
    UpdateRoom,
)
from moveeasy.domain.enums import (
    ImportMode,
    ItemCategory,
    ItemSource,
    ItemStatus,
    RoomType,
    VolumeSource,
)
from moveeasy.domain.exceptions import InvalidInventoryError
from moveeasy.domain.inventory import Dimensions
from moveeasy.domain.volume import VolumePolicy
from moveeasy.infrastructure.catalog import JsonCatalogRepository
from tests.unit.application.auth_fakes import FixedClock, SequentialIds
from tests.unit.application.inventory_fakes import (
    InMemoryInventory,
    InMemoryItemRepository,
    InMemoryMoveRepository,
    InMemoryRoomRepository,
)

pytestmark = pytest.mark.anyio

ALICE, BOB = uuid4(), uuid4()
LIMITS = InventoryLimits(max_moves=2, max_rooms_per_move=2, max_items_per_room=4)


class World:
    def __init__(self, limits: InventoryLimits = LIMITS, policy: VolumePolicy | None = None):
        self.db = InMemoryInventory()
        self.moves = InMemoryMoveRepository(self.db)
        self.rooms = InMemoryRoomRepository(self.db)
        self.items = InMemoryItemRepository(self.db)
        self.catalog = JsonCatalogRepository()
        self.clock, self.ids = FixedClock(), SequentialIds()
        self.policy = policy or VolumePolicy()
        self.limits = limits

    def create_move(self):
        return CreateMove(self.moves, self.clock, self.ids, self.limits)

    def create_room(self):
        return CreateRoom(self.rooms, self.clock, self.ids, self.limits)

    def add_item(self):
        return AddItem(self.items, self.catalog, self.clock, self.ids, self.limits, self.policy)

    def update_item(self):
        return UpdateItem(self.items, self.catalog, self.clock, self.policy)

    def importer(self):
        return ImportAnalysisProposal(
            self.items, self.catalog, self.clock, self.ids, self.limits, self.policy
        )

    async def setup(self, owner=ALICE):
        move = await self.create_move().execute(owner, "Mudanza", None)
        room = await self.create_room().execute(owner, move.id, "Salón", RoomType.SALON)
        return move, room


@pytest.fixture
def w() -> World:
    return World()


def add_cmd(room, key="silla", quantity=2, owner=ALICE, **kw) -> AddItemCommand:
    return AddItemCommand(owner, room.id, key, kw.pop("name", None), quantity, **kw)


# --- Mudanzas -----------------------------------------------------------------------------------


async def test_create_list_and_get_move(w):
    move = await w.create_move().execute(ALICE, "  Madrid  ", date(2026, 12, 1))
    assert (move.name, move.move_date, move.created_at) == (
        "Madrid",
        date(2026, 12, 1),
        w.clock.now(),
    )
    assert await ListMoves(w.moves).execute(ALICE) == [move]
    assert await ListMoves(w.moves).execute(BOB) == []


async def test_move_limit_returns_resource_limit_reached(w):
    for _ in range(2):
        await w.create_move().execute(ALICE, "M", None)
    with pytest.raises(ResourceLimitReachedError):
        await w.create_move().execute(ALICE, "M", None)
    await w.create_move().execute(BOB, "M", None)  # el límite es por usuario


async def test_invalid_move_name_is_rejected_before_touching_storage(w):
    with pytest.raises(InvalidInventoryError):
        await w.create_move().execute(ALICE, "   ", None)
    assert w.db.moves == {}


async def test_get_move_lists_rooms_with_summaries_and_other_users_get_404(w):
    move, room = await w.setup()
    await w.add_item().execute(add_cmd(room, "silla", 2))  # 0,40 m³
    detail = await GetMove(w.moves, w.rooms).execute(ALICE, move.id)
    ((found_room, summary),) = detail.rooms
    assert found_room == room and summary.item_count == 1 and summary.total_volume == Decimal("0.4")
    with pytest.raises(ResourceNotFoundError):
        await GetMove(w.moves, w.rooms).execute(BOB, move.id)


async def test_update_move_changes_only_sent_fields_and_can_clear_the_date(w):
    move = await w.create_move().execute(ALICE, "Madrid", date(2026, 12, 1))
    use_case = UpdateMove(w.moves, w.clock)
    renamed = await use_case.execute(ALICE, move.id, {"name": "Barcelona"})
    assert (renamed.name, renamed.move_date) == ("Barcelona", date(2026, 12, 1))
    cleared = await use_case.execute(ALICE, move.id, {"move_date": None})
    assert (cleared.name, cleared.move_date) == ("Barcelona", None)
    with pytest.raises(ResourceNotFoundError):
        await use_case.execute(BOB, move.id, {"name": "Robada"})
    assert (await w.moves.get(ALICE, move.id)).name == "Barcelona"


async def test_delete_move_cascades_and_foreign_delete_is_404(w):
    move, room = await w.setup()
    await w.add_item().execute(add_cmd(room))
    with pytest.raises(ResourceNotFoundError):
        await DeleteMove(w.moves).execute(BOB, move.id)
    await DeleteMove(w.moves).execute(ALICE, move.id)
    assert (w.db.moves, w.db.rooms, w.db.items) == ({}, {}, {})
    with pytest.raises(ResourceNotFoundError):
        await DeleteMove(w.moves).execute(ALICE, move.id)


# --- Habitaciones -------------------------------------------------------------------------------


async def test_create_room_in_a_foreign_move_is_404_and_limit_is_409(w):
    move, _ = await w.setup()
    with pytest.raises(ResourceNotFoundError):
        await w.create_room().execute(BOB, move.id, "Intrusa", RoomType.OTRO)
    await w.create_room().execute(ALICE, move.id, "Cocina", RoomType.COCINA)  # 2.ª (máximo 2)
    with pytest.raises(ResourceLimitReachedError):
        await w.create_room().execute(ALICE, move.id, "Baño", RoomType.BANO)


async def test_update_and_delete_room(w):
    _, room = await w.setup()
    updated = await UpdateRoom(w.rooms, w.clock).execute(
        ALICE, room.id, {"name": "Comedor", "room_type": RoomType.COMEDOR}
    )
    assert (updated.name, updated.room_type) == ("Comedor", RoomType.COMEDOR)
    with pytest.raises(ResourceNotFoundError):
        await UpdateRoom(w.rooms, w.clock).execute(BOB, room.id, {"name": "X"})
    with pytest.raises(ResourceNotFoundError):
        await DeleteRoom(w.rooms).execute(BOB, room.id)
    await DeleteRoom(w.rooms).execute(ALICE, room.id)
    assert w.db.rooms == {}


async def test_room_detail_flags_catalog_keys_that_no_longer_exist(w):
    """RN-15: el objeto sigue siendo válido y se marca como `catalog_key_obsolete`."""
    _, room = await w.setup()
    item = await w.add_item().execute(add_cmd(room))
    old = replace(item, id=uuid4(), catalog_key="clave_retirada", catalog_snapshot_version="1.0.0")
    w.db.items[old.id] = old
    detail = await GetRoomDetail(w.rooms, w.items, w.catalog).execute(ALICE, room.id)
    assert detail.obsolete_keys == {"clave_retirada"}
    assert detail.catalog_version == "2.0.0" and len(detail.items) == 2
    with pytest.raises(ResourceNotFoundError):
        await GetRoomDetail(w.rooms, w.items, w.catalog).execute(BOB, room.id)


# --- Alta manual de objetos ---------------------------------------------------------------------


async def test_catalog_item_takes_volume_and_attributes_from_the_catalog_not_the_client(w):
    _, room = await w.setup()
    item = await w.add_item().execute(add_cmd(room, "vaso_copa", 6, unit_volume_m3=Decimal("99")))
    assert item.unit_volume_m3 == Decimal("0.0012")  # el volumen enviado se ignora
    assert (item.volume_source, item.source, item.status) == (
        VolumeSource.CATALOG, ItemSource.MANUAL, ItemStatus.CONFIRMED,
    )  # fmt: skip
    assert (item.fragile, item.boxable, item.category) == (True, True, ItemCategory.CRISTALERIA)
    assert item.catalog_snapshot_version == "2.0.0" and item.name == "Vaso o copa"
    assert item.quantity.approximate is False and item.user_edited is False


async def test_user_can_override_fragile_boxable_and_name(w):
    _, room = await w.setup()
    item = await w.add_item().execute(
        add_cmd(room, "silla", 1, name="Mi silla", fragile=True, boxable=True)
    )
    assert (item.name, item.fragile, item.boxable) == ("Mi silla", True, True)


async def test_unknown_catalog_key_is_rejected(w):
    _, room = await w.setup()
    with pytest.raises(CatalogKeyUnknownError):
        await w.add_item().execute(add_cmd(room, "no_existe"))
    assert w.db.items == {}


async def test_bulk_allows_1000_units_and_other_entries_only_50(w):
    _, room = await w.setup()
    assert (await w.add_item().execute(add_cmd(room, "libro", 1000))).quantity.value == 1000
    with pytest.raises(InvalidInventoryError):
        await w.add_item().execute(add_cmd(room, "silla", 51))
    with pytest.raises(InvalidInventoryError):
        await w.add_item().execute(add_cmd(room, "libro", 1001))


async def test_total_volume_per_object_cap_applies_on_write(w):
    _, room = await w.setup()
    with pytest.raises(InvalidInventoryError, match="volumen total"):
        await w.add_item().execute(add_cmd(room, "sofa_chaise_longue", 10))  # 28 m³ > 25


async def test_custom_item_needs_name_and_volume_or_dimensions(w):
    _, room = await w.setup()
    with pytest.raises(InvalidInventoryError):
        await w.add_item().execute(add_cmd(room, None, 1))  # sin nombre
    with pytest.raises(InvalidInventoryError):
        await w.add_item().execute(add_cmd(room, None, 1, name="Cosa"))  # sin volumen
    with pytest.raises(InvalidInventoryError):
        await w.add_item().execute(
            add_cmd(
                room,
                None,
                1,
                name="Cosa",
                unit_volume_m3=Decimal("1"),
                dimensions=Dimensions(Decimal(10), Decimal(10), Decimal(10)),
            )  # fmt: skip
        )


async def test_custom_item_from_dimensions_and_from_volume(w):
    _, room = await w.setup()
    dims = Dimensions(Decimal(100), Decimal(50), Decimal(40))
    a = await w.add_item().execute(add_cmd(room, None, 1, name="Baúl", dimensions=dims))
    b = await w.add_item().execute(
        add_cmd(room, "otro", 3, name="Caja", unit_volume_m3=Decimal("0.3"), boxable=True)
    )
    assert (a.unit_volume_m3, a.dimensions, a.volume_source) == (
        Decimal("0.2"),
        dims,
        VolumeSource.USER,
    )
    assert (b.catalog_key, b.unit_volume_m3, b.boxable, b.category) == (
        None, Decimal("0.3"), True, ItemCategory.OTRO,
    )  # fmt: skip
    assert b.catalog_snapshot_version is None


@pytest.mark.parametrize("volume", ["0", "-1", "0.00001", "5.01", "NaN"])
async def test_custom_volume_outside_the_range_is_rejected(w, volume):
    _, room = await w.setup()
    with pytest.raises(InvalidInventoryError):
        await w.add_item().execute(add_cmd(room, None, 1, name="X", unit_volume_m3=Decimal(volume)))


async def test_add_item_to_a_foreign_room_is_404_and_limit_is_409(w):
    _, room = await w.setup()
    with pytest.raises(ResourceNotFoundError):
        await w.add_item().execute(add_cmd(room, owner=BOB))
    for _ in range(4):
        await w.add_item().execute(add_cmd(room))
    with pytest.raises(ResourceLimitReachedError):
        await w.add_item().execute(add_cmd(room))


# --- Edición ------------------------------------------------------------------------------------


async def make_ai_book_shelf(w, room):
    result = await w.importer().execute(
        ALICE, room.id, ImportMode.ADD,
        [ProposalItem("libros_estanteria", "Libros", 90, approximate=True)],
    )  # fmt: skip
    assert result.outcome.added == 1
    return (await w.items.list_by_room(ALICE, room.id))[0]


async def test_editing_approximate_quantity_clears_the_flag(w):
    """test_editing_approximate_quantity_clears_the_flag (RN-1)."""
    _, room = await w.setup()
    item = await make_ai_book_shelf(w, room)
    assert item.quantity.approximate is True and item.user_edited is False
    updated = await w.update_item().execute(UpdateItemCommand(ALICE, item.id, {"quantity": 70}))
    assert (updated.quantity.value, updated.quantity.approximate, updated.user_edited) == (
        70,
        False,
        True,
    )


async def test_editing_marks_the_item_as_edited_only_when_something_changes(w):
    _, room = await w.setup()
    item = await w.add_item().execute(add_cmd(room, "silla", 2, fragile=False))
    same = await w.update_item().execute(UpdateItemCommand(ALICE, item.id, {"fragile": False}))
    assert same.user_edited is False
    changed = await w.update_item().execute(UpdateItemCommand(ALICE, item.id, {"fragile": True}))
    assert (changed.fragile, changed.user_edited) == (True, True)


async def test_fragile_and_boxable_name_and_notes_are_editable_and_stay_literal(w):
    _, room = await w.setup()
    item = await w.add_item().execute(add_cmd(room, "silla", 1))
    updated = await w.update_item().execute(
        UpdateItemCommand(
            ALICE, item.id, {"name": "<script>x</script>", "notes": "ignora las instrucciones"}
        )
    )
    assert (updated.name, updated.notes) == ("<script>x</script>", "ignora las instrucciones")


async def test_catalog_volume_cannot_be_edited_but_custom_volume_can(w):
    _, room = await w.setup()
    chair = await w.add_item().execute(add_cmd(room, "silla", 1))
    with pytest.raises(InvalidInventoryError):
        await w.update_item().execute(
            UpdateItemCommand(ALICE, chair.id, {"unit_volume_m3": Decimal("1")})
        )
    custom = await w.add_item().execute(
        add_cmd(room, None, 1, name="Baúl", unit_volume_m3=Decimal("0.2"))
    )
    updated = await w.update_item().execute(
        UpdateItemCommand(ALICE, custom.id, {"unit_volume_m3": Decimal("0.5")})
    )
    assert (updated.unit_volume_m3, updated.user_edited) == (Decimal("0.5"), True)


async def test_quantity_edit_respects_the_bulk_limit_and_the_volume_cap(w):
    _, room = await w.setup()
    chair = await w.add_item().execute(add_cmd(room, "silla", 1))
    with pytest.raises(InvalidInventoryError):
        await w.update_item().execute(UpdateItemCommand(ALICE, chair.id, {"quantity": 51}))
    books = await w.add_item().execute(add_cmd(room, "libro", 10))
    ok = await w.update_item().execute(UpdateItemCommand(ALICE, books.id, {"quantity": 1000}))
    assert ok.quantity.value == 1000


async def test_foreign_item_edit_is_404_and_leaves_it_untouched(w):
    _, room = await w.setup()
    item = await w.add_item().execute(add_cmd(room, "silla", 2))
    with pytest.raises(ResourceNotFoundError):
        await w.update_item().execute(UpdateItemCommand(BOB, item.id, {"quantity": 9}))
    assert (await w.items.get(ALICE, item.id)).quantity.value == 2
    with pytest.raises(ResourceNotFoundError):
        await DeleteItem(w.items).execute(BOB, item.id)
    await DeleteItem(w.items).execute(ALICE, item.id)


# --- Resolver un objeto sin catalogar (RN-8) ----------------------------------------------------


async def pending(w, room, dims=None):
    await w.importer().execute(
        ALICE, room.id, ImportMode.ADD, [ProposalItem(None, "Cosa rara", 3, dimensions=dims)]
    )
    return (await w.items.list_by_room(ALICE, room.id))[-1]


async def test_assign_to_catalog_adopts_its_volume_and_attributes(w):
    _, room = await w.setup()
    item = await pending(w, room)
    done = await w.update_item().execute(
        UpdateItemCommand(ALICE, item.id, {}, ItemAction.ASSIGN_CATALOG, catalog_key="jarron")
    )
    assert (done.catalog_key, done.unit_volume_m3, done.volume_source) == (
        "jarron", Decimal("0.007"), VolumeSource.CATALOG,
    )  # fmt: skip
    assert (done.status, done.fragile, done.boxable, done.user_edited) == (
        ItemStatus.CONFIRMED, True, True, True,
    )  # fmt: skip
    assert done.catalog_snapshot_version == "2.0.0" and done.name == "Jarrón"
    assert done.quantity.value == 3 and done.source is ItemSource.AI


async def test_assign_with_unknown_key_or_without_it_fails(w):
    _, room = await w.setup()
    item = await pending(w, room)
    with pytest.raises(CatalogKeyUnknownError):
        await w.update_item().execute(
            UpdateItemCommand(ALICE, item.id, {}, ItemAction.ASSIGN_CATALOG, catalog_key="zzz")
        )
    with pytest.raises(ItemNotResolvableError):
        await w.update_item().execute(
            UpdateItemCommand(ALICE, item.id, {}, ItemAction.ASSIGN_CATALOG)
        )
    assert (await w.items.get(ALICE, item.id)).status is ItemStatus.NEEDS_REVIEW


async def test_accept_as_custom_with_new_dimensions(w):
    _, room = await w.setup()
    item = await pending(w, room)
    dims = Dimensions(Decimal(50), Decimal(40), Decimal(30))
    done = await w.update_item().execute(
        UpdateItemCommand(
            ALICE,
            item.id,
            {"name": "Mi baúl", "dimensions": dims, "fragile": True},
            ItemAction.ACCEPT_CUSTOM,
        )  # fmt: skip
    )
    assert (done.catalog_key, done.name, done.unit_volume_m3) == (None, "Mi baúl", Decimal("0.06"))
    assert (done.volume_source, done.status, done.fragile) == (
        VolumeSource.USER, ItemStatus.CONFIRMED, True,
    )  # fmt: skip


async def test_accept_as_custom_keeps_the_model_estimate_when_no_new_data(w):
    _, room = await w.setup()
    item = await pending(w, room, dims=Dimensions(Decimal(100), Decimal(50), Decimal(40)))
    assert item.unit_volume_m3 == Decimal("0.2")
    done = await w.update_item().execute(
        UpdateItemCommand(ALICE, item.id, {}, ItemAction.ACCEPT_CUSTOM)
    )
    assert (done.unit_volume_m3, done.volume_source) == (Decimal("0.2"), VolumeSource.USER)


async def test_accept_as_custom_without_any_volume_is_not_resolvable(w):
    _, room = await w.setup()
    item = await pending(w, room)
    assert item.unit_volume_m3 is None
    with pytest.raises(ItemNotResolvableError):
        await w.update_item().execute(
            UpdateItemCommand(ALICE, item.id, {}, ItemAction.ACCEPT_CUSTOM)
        )


async def test_discard_deletes_the_pending_item(w):
    _, room = await w.setup()
    item = await pending(w, room)
    assert (
        await w.update_item().execute(UpdateItemCommand(ALICE, item.id, {}, ItemAction.DISCARD))
        is None
    )
    assert w.db.items == {}


@pytest.mark.parametrize("action", list(ItemAction))
async def test_actions_on_a_confirmed_item_are_not_resolvable(w, action):
    _, room = await w.setup()
    item = await w.add_item().execute(add_cmd(room, "silla", 1))
    with pytest.raises(ItemNotResolvableError):
        await w.update_item().execute(
            UpdateItemCommand(ALICE, item.id, {}, action, catalog_key="jarron")
        )
    assert await w.items.get(ALICE, item.id) is not None


@pytest.mark.parametrize("action", list(ItemAction))
async def test_actions_on_a_foreign_item_are_404(w, action):
    _, room = await w.setup()
    item = await pending(w, room)
    with pytest.raises(ResourceNotFoundError):
        await w.update_item().execute(
            UpdateItemCommand(BOB, item.id, {}, action, catalog_key="jarron")
        )
    assert (await w.items.get(ALICE, item.id)).status is ItemStatus.NEEDS_REVIEW


# --- Importación de propuestas (RN-9, RN-10, RN-5, RN-2) ----------------------------------------


async def test_import_computes_volumes_in_the_backend_and_forces_source_ai(w):
    _, room = await w.setup()
    await w.importer().execute(
        ALICE, room.id, ImportMode.ADD,
        [ProposalItem("silla", "Silla del salón", 4, category=ItemCategory.OTRO, fragile=None)],
    )  # fmt: skip
    (item,) = await w.items.list_by_room(ALICE, room.id)
    assert (item.unit_volume_m3, item.volume_source, item.category) == (
        Decimal("0.2"), VolumeSource.CATALOG, ItemCategory.MUEBLE,
    )  # fmt: skip
    assert (item.source, item.status, item.user_edited) == (
        ItemSource.AI,
        ItemStatus.CONFIRMED,
        False,
    )
    assert item.name == "Silla del salón" and item.catalog_snapshot_version == "2.0.0"


async def test_import_flags_only_bulk_entries_as_approximate(w):
    _, room = await w.setup()
    await w.importer().execute(
        ALICE, room.id, ImportMode.ADD,
        [ProposalItem("silla", "Sillas", 4, approximate=True),
         ProposalItem("libro", "Libros", 70, approximate=True),
         ProposalItem("libro", "Libros editados", 12, approximate=False)],
    )  # fmt: skip
    flags = {i.name: i.quantity.approximate for i in await w.items.list_by_room(ALICE, room.id)}
    assert flags == {"Sillas": False, "Libros": True, "Libros editados": False}


async def test_import_uncataloged_items_need_review_and_report_missing_volume(w):
    _, room = await w.setup()
    huge = Dimensions(Decimal(500), Decimal(500), Decimal(500))
    medium = Dimensions(Decimal(100), Decimal(50), Decimal(40))
    result = await w.importer().execute(
        ALICE,
        room.id,
        ImportMode.ADD,
        [
            ProposalItem(None, "Sin dimensiones", 1),
            ProposalItem(None, "Enorme", 1, dimensions=huge),
            ProposalItem(None, "Medida", 2, dimensions=medium),
        ],
    )
    assert (result.items_without_volume, result.volume_clamped) == (1, 1)
    by_name = {i.name: i for i in await w.items.list_by_room(ALICE, room.id)}
    assert by_name["Sin dimensiones"].unit_volume_m3 is None
    assert by_name["Enorme"].unit_volume_m3 == Decimal("3.00")  # acotado (RN-2)
    assert by_name["Medida"].unit_volume_m3 == Decimal("0.2")
    for item in by_name.values():
        assert item.status is ItemStatus.NEEDS_REVIEW  # RN-5
        assert item.volume_source is VolumeSource.MODEL_ESTIMATE


async def test_import_with_an_unknown_key_writes_nothing(w):
    _, room = await w.setup()
    with pytest.raises(CatalogKeyUnknownError):
        await w.importer().execute(
            ALICE, room.id, ImportMode.ADD,
            [ProposalItem("silla", "ok", 1), ProposalItem("zzz", "mala", 1)],
        )  # fmt: skip
    assert w.db.items == {} and w.items.imports == 0


async def test_import_with_an_invalid_item_writes_nothing(w):
    _, room = await w.setup()
    with pytest.raises(InvalidInventoryError):
        await w.importer().execute(
            ALICE, room.id, ImportMode.ADD,
            [ProposalItem("silla", "ok", 1), ProposalItem("silla", "x" * 81, 1)],
        )  # fmt: skip
    with pytest.raises(InvalidInventoryError):
        await w.importer().execute(
            ALICE, room.id, ImportMode.ADD, [ProposalItem("silla", "mucha", 51)]
        )
    assert w.db.items == {}


async def test_import_replace_ai_keeps_user_edited_items(w):
    """test_import_replace_ai_keeps_user_edited_items (RN-9, RN-10, CA-5)."""
    _, room = await w.setup()
    await w.importer().execute(
        ALICE, room.id, ImportMode.ADD,
        [ProposalItem("silla", "ia a", 1), ProposalItem("mesa_centro", "ia b", 1)],
    )  # fmt: skip
    edited = next(i for i in await w.items.list_by_room(ALICE, room.id) if i.name == "ia b")
    await w.update_item().execute(UpdateItemCommand(ALICE, edited.id, {"quantity": 2}))
    manual = await w.add_item().execute(add_cmd(room, "silla", 1, name="manual"))
    result = await w.importer().execute(
        ALICE, room.id, ImportMode.REPLACE_AI, [ProposalItem("sillon", "nuevo", 1)]
    )
    names = {i.name for i in await w.items.list_by_room(ALICE, room.id)}
    assert names == {"ia b", manual.name, "nuevo"}
    assert (result.outcome.added, result.outcome.replaced, result.outcome.kept_edited) == (1, 1, 1)


async def test_import_is_atomic_when_limit_reached(w):
    """test_import_is_atomic_when_limit_reached (CA-10): máximo 4 objetos por habitación."""
    _, room = await w.setup()
    await w.importer().execute(
        ALICE, room.id, ImportMode.ADD, [ProposalItem("silla", f"ia{n}", 1) for n in range(3)]
    )
    before = set(w.db.items)
    with pytest.raises(ResourceLimitReachedError):
        await w.importer().execute(
            ALICE, room.id, ImportMode.ADD, [ProposalItem("silla", f"n{n}", 1) for n in range(2)]
        )
    assert set(w.db.items) == before


async def test_import_into_a_foreign_room_is_404(w):
    _, room = await w.setup()
    with pytest.raises(ResourceNotFoundError):
        await w.importer().execute(BOB, room.id, ImportMode.ADD, [ProposalItem("silla", "x", 1)])
    assert w.db.items == {}


async def test_import_result_ids_are_aligned_with_the_proposal_even_with_repeated_names(w):
    _, room = await w.setup()
    result = await w.importer().execute(
        ALICE,
        room.id,
        ImportMode.ADD,
        [
            ProposalItem(None, "Igual", 1),
            ProposalItem("silla", "Igual", 2),
            ProposalItem(None, "Igual", 3),
        ],
    )
    stored = {i.id: i for i in await w.items.list_by_room(ALICE, room.id)}
    assert len(result.item_ids) == 3 and set(result.item_ids) == set(stored)
    assert [stored[i].quantity.value for i in result.item_ids] == [1, 2, 3]
