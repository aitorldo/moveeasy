"""Casos de uso del inventario (spec 06 §4): mudanzas, habitaciones y objetos.

Todos reciben el `owner_id` del token y lo pasan a cada consulta: un recurso de otro usuario es
indistinguible de uno inexistente (`ResourceNotFoundError`, RN-11). El volumen lo calcula siempre
el BACKEND (catálogo o dimensiones); nada de lo que envíe el cliente decide `source`, `status`,
`volume_source` ni `owner_id`.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from moveeasy.application.dto import ImportOutcome, RoomSummary
from moveeasy.application.errors import (
    CatalogKeyUnknownError,
    ItemNotResolvableError,
    ResourceNotFoundError,
)
from moveeasy.application.ports import (
    CatalogRepository,
    Clock,
    IdGenerator,
    ItemRepository,
    MoveRepository,
    RoomRepository,
)
from moveeasy.domain.catalog import Catalog, CatalogItem
from moveeasy.domain.constants import CATALOG_VOLUME_MAX_M3, CATALOG_VOLUME_MIN_M3, OTHER_KEY
from moveeasy.domain.enums import (
    ImportMode,
    ItemCategory,
    ItemSource,
    ItemStatus,
    RoomType,
    VolumeSource,
)
from moveeasy.domain.exceptions import InvalidInventoryError
from moveeasy.domain.inventory import Dimensions, Move, Quantity, Room, RoomItem
from moveeasy.domain.volume import (
    VolumePolicy,
    cap_quantity_by_volume,
    max_quantity_for,
    volume_from_dimensions,
)

_VOLUME_PLACES = Decimal("0.000001")  # la columna guarda 6 decimales


@dataclass(frozen=True)
class InventoryLimits:
    """Límites por usuario (spec 06 §5). Configurables; los valida el repositorio atómicamente."""

    max_moves: int
    max_rooms_per_move: int
    max_items_per_room: int


class ItemAction(StrEnum):
    """Resolución de un objeto sin catalogar (RN-8)."""

    ASSIGN_CATALOG = "assign_catalog"
    ACCEPT_CUSTOM = "accept_custom"
    DISCARD = "discard"


# --- Mudanzas -----------------------------------------------------------------------------------


class CreateMove:
    def __init__(
        self, moves: MoveRepository, clock: Clock, ids: IdGenerator, limits: InventoryLimits
    ) -> None:
        self._moves, self._clock, self._ids, self._limits = moves, clock, ids, limits

    async def execute(self, owner_id: UUID, name: str, move_date: date | None) -> Move:
        now = self._clock.now()
        move = Move(self._ids.new_id(), owner_id, name, move_date, now, now)
        await self._moves.add_with_limit(move, self._limits.max_moves)
        return move


class ListMoves:
    def __init__(self, moves: MoveRepository) -> None:
        self._moves = moves

    async def execute(self, owner_id: UUID) -> list[Move]:
        return await self._moves.list_by_owner(owner_id)


@dataclass(frozen=True)
class MoveDetail:
    move: Move
    rooms: tuple[tuple[Room, RoomSummary], ...]


class GetMove:
    def __init__(self, moves: MoveRepository, rooms: RoomRepository) -> None:
        self._moves, self._rooms = moves, rooms

    async def execute(self, owner_id: UUID, move_id: UUID) -> MoveDetail:
        move = await self._moves.get(owner_id, move_id)
        if move is None:
            raise ResourceNotFoundError
        rooms = await self._rooms.list_by_move(owner_id, move_id)
        summaries = {s.room_id: s for s in await self._rooms.summaries(owner_id, move_id)}
        empty = (Decimal(0), 0, 0)
        return MoveDetail(
            move,
            tuple(
                (r, summaries.get(r.id) or RoomSummary(r.id, empty[1], empty[0], empty[2]))
                for r in rooms
            ),
        )


class UpdateMove:
    def __init__(self, moves: MoveRepository, clock: Clock) -> None:
        self._moves, self._clock = moves, clock

    async def execute(self, owner_id: UUID, move_id: UUID, changes: Mapping[str, Any]) -> Move:
        """`changes` solo lleva los campos que el cliente envió (`move_date: None` la borra)."""
        move = await self._moves.get(owner_id, move_id)
        if move is None:
            raise ResourceNotFoundError
        updated = replace(
            move,
            name=changes.get("name", move.name),
            move_date=changes["move_date"] if "move_date" in changes else move.move_date,
            updated_at=self._clock.now(),
        )
        if not await self._moves.save(updated):
            raise ResourceNotFoundError
        return updated


class DeleteMove:
    def __init__(self, moves: MoveRepository) -> None:
        self._moves = moves

    async def execute(self, owner_id: UUID, move_id: UUID) -> None:
        if not await self._moves.delete(owner_id, move_id):
            raise ResourceNotFoundError


# --- Habitaciones -------------------------------------------------------------------------------


class CreateRoom:
    def __init__(
        self, rooms: RoomRepository, clock: Clock, ids: IdGenerator, limits: InventoryLimits
    ) -> None:
        self._rooms, self._clock, self._ids, self._limits = rooms, clock, ids, limits

    async def execute(self, owner_id: UUID, move_id: UUID, name: str, room_type: RoomType) -> Room:
        now = self._clock.now()
        room = Room(self._ids.new_id(), move_id, owner_id, name, room_type, 0, now, now)
        stored = await self._rooms.add_with_limit(room, self._limits.max_rooms_per_move)
        if stored is None:
            raise ResourceNotFoundError
        return stored


class UpdateRoom:
    def __init__(self, rooms: RoomRepository, clock: Clock) -> None:
        self._rooms, self._clock = rooms, clock

    async def execute(self, owner_id: UUID, room_id: UUID, changes: Mapping[str, Any]) -> Room:
        room = await self._rooms.get(owner_id, room_id)
        if room is None:
            raise ResourceNotFoundError
        updated = replace(
            room,
            name=changes.get("name", room.name),
            room_type=changes.get("room_type", room.room_type),
            updated_at=self._clock.now(),
        )
        if not await self._rooms.save(updated):
            raise ResourceNotFoundError
        return updated


class DeleteRoom:
    def __init__(self, rooms: RoomRepository) -> None:
        self._rooms = rooms

    async def execute(self, owner_id: UUID, room_id: UUID) -> None:
        if not await self._rooms.delete(owner_id, room_id):
            raise ResourceNotFoundError


@dataclass(frozen=True)
class RoomDetail:
    room: Room
    items: tuple[RoomItem, ...]
    catalog_version: str
    obsolete_keys: frozenset[str]  # claves de catálogo que ya no existen (RN-15)


class GetRoomDetail:
    def __init__(
        self, rooms: RoomRepository, items: ItemRepository, catalog: CatalogRepository
    ) -> None:
        self._rooms, self._items, self._catalog = rooms, items, catalog

    async def execute(self, owner_id: UUID, room_id: UUID) -> RoomDetail:
        room = await self._rooms.get(owner_id, room_id)
        if room is None:
            raise ResourceNotFoundError
        items = await self._items.list_by_room(owner_id, room_id)
        catalog = self._catalog.get_catalog()
        return RoomDetail(room, tuple(items), catalog.version, obsolete_keys(items, catalog))


def obsolete_keys(items: Sequence[RoomItem], catalog: Catalog) -> frozenset[str]:
    return frozenset(
        i.catalog_key for i in items if i.catalog_key is not None and i.catalog_key not in catalog
    )


# --- Objetos: reglas comunes --------------------------------------------------------------------


def _round_volume(value: Decimal) -> Decimal:
    return value.quantize(_VOLUME_PLACES, rounding=ROUND_HALF_UP)


def _user_volume(
    unit_volume_m3: Decimal | None, dimensions: Dimensions | None
) -> tuple[Decimal, Dimensions | None] | None:
    """Volumen que da el USUARIO (valor o dimensiones). Se acota al rango del catálogo; no se
    recorta en silencio: fuera de rango es un error de entrada."""
    if unit_volume_m3 is not None and dimensions is not None:
        raise InvalidInventoryError("indica el volumen o las dimensiones, no ambos")
    if unit_volume_m3 is None and dimensions is None:
        return None
    volume = _round_volume(unit_volume_m3 if unit_volume_m3 is not None else dimensions.volume_m3)  # type: ignore[union-attr]
    if not volume.is_finite() or not CATALOG_VOLUME_MIN_M3 <= volume <= CATALOG_VOLUME_MAX_M3:
        raise InvalidInventoryError("volumen fuera del rango permitido")
    return volume, dimensions


class _ItemRules:
    """Reglas compartidas por alta, edición e importación."""

    def __init__(self, catalog: CatalogRepository, policy: VolumePolicy) -> None:
        self._catalog = catalog
        self.policy = policy

    @property
    def catalog(self) -> Catalog:
        return self._catalog.get_catalog()

    def entry(self, key: str) -> CatalogItem:
        catalog = self.catalog
        if key not in catalog or key == OTHER_KEY:
            raise CatalogKeyUnknownError(key)
        return catalog.get(key)

    def require_quantity(self, entry: CatalogItem | None, quantity: int) -> None:
        if quantity > max_quantity_for(entry):
            raise InvalidInventoryError("cantidad por encima del máximo permitido")

    def require_volume_cap(self, quantity: int, unit_volume: Decimal | None) -> None:
        if unit_volume is None:
            return
        if cap_quantity_by_volume(quantity, unit_volume, self.policy).clamped:
            raise InvalidInventoryError("volumen total del objeto por encima del máximo")


# --- Objetos: alta manual -----------------------------------------------------------------------


@dataclass(frozen=True)
class AddItemCommand:
    owner_id: UUID
    room_id: UUID
    catalog_key: str | None
    name: str | None
    quantity: int
    category: ItemCategory | None = None
    fragile: bool | None = None
    boxable: bool | None = None
    notes: str = ""
    unit_volume_m3: Decimal | None = None
    dimensions: Dimensions | None = None


class AddItem:
    def __init__(
        self,
        items: ItemRepository,
        catalog: CatalogRepository,
        clock: Clock,
        ids: IdGenerator,
        limits: InventoryLimits,
        policy: VolumePolicy,
    ) -> None:
        self._items, self._clock, self._ids, self._limits = items, clock, ids, limits
        self._rules = _ItemRules(catalog, policy)

    async def execute(self, cmd: AddItemCommand) -> RoomItem:
        item = self._build(cmd)
        if not await self._items.add_with_limit(item, self._limits.max_items_per_room):
            raise ResourceNotFoundError
        return item

    def _build(self, cmd: AddItemCommand) -> RoomItem:
        rules, now = self._rules, self._clock.now()
        common: dict[str, Any] = {
            "id": self._ids.new_id(),
            "room_id": cmd.room_id,
            "owner_id": cmd.owner_id,
            "source": ItemSource.MANUAL,
            "status": ItemStatus.CONFIRMED,
            "notes": cmd.notes,
            "user_edited": False,
            "created_at": now,
            "updated_at": now,
        }
        if cmd.catalog_key is not None and cmd.catalog_key != OTHER_KEY:
            entry = rules.entry(cmd.catalog_key)
            rules.require_quantity(entry, cmd.quantity)
            rules.require_volume_cap(cmd.quantity, entry.volume_m3)
            return RoomItem(
                catalog_key=entry.key,
                name=cmd.name or entry.name,
                category=entry.category,
                quantity=Quantity(cmd.quantity, approximate=False),
                unit_volume_m3=entry.volume_m3,
                volume_source=VolumeSource.CATALOG,
                dimensions=None,
                fragile=entry.fragile if cmd.fragile is None else cmd.fragile,
                boxable=entry.boxable if cmd.boxable is None else cmd.boxable,
                catalog_snapshot_version=rules.catalog.version,
                **common,
            )
        if not cmd.name:
            raise InvalidInventoryError("un objeto personalizado necesita nombre")
        given = _user_volume(cmd.unit_volume_m3, cmd.dimensions)
        if given is None:
            raise InvalidInventoryError("un objeto personalizado necesita volumen o dimensiones")
        volume, dimensions = given
        rules.require_quantity(None, cmd.quantity)
        rules.require_volume_cap(cmd.quantity, volume)
        return RoomItem(
            catalog_key=None,
            name=cmd.name,
            category=cmd.category or ItemCategory.OTRO,
            quantity=Quantity(cmd.quantity, approximate=False),
            unit_volume_m3=volume,
            volume_source=VolumeSource.USER,
            dimensions=dimensions,
            fragile=bool(cmd.fragile),
            boxable=bool(cmd.boxable),
            catalog_snapshot_version=None,
            **common,
        )


# --- Objetos: edición y resolución --------------------------------------------------------------


@dataclass(frozen=True)
class UpdateItemCommand:
    owner_id: UUID
    item_id: UUID
    changes: Mapping[str, Any]  # solo lo enviado: name, quantity, fragile, boxable, notes, ...
    action: ItemAction | None = None
    catalog_key: str | None = None  # acción assign_catalog


_EDITABLE = ("name", "fragile", "boxable", "notes")


class UpdateItem:
    """Edita un objeto (RN-1, RN-10) o lo resuelve si está sin catalogar (RN-8)."""

    def __init__(
        self,
        items: ItemRepository,
        catalog: CatalogRepository,
        clock: Clock,
        policy: VolumePolicy,
    ) -> None:
        self._items, self._clock = items, clock
        self._rules = _ItemRules(catalog, policy)

    async def execute(self, cmd: UpdateItemCommand) -> RoomItem | None:
        """Devuelve el objeto actualizado, o None si la acción fue descartarlo."""
        item = await self._items.get(cmd.owner_id, cmd.item_id)
        if item is None:
            raise ResourceNotFoundError
        if cmd.action is ItemAction.DISCARD:
            self._require_pending(item)
            if not await self._items.delete(cmd.owner_id, cmd.item_id):
                raise ResourceNotFoundError
            return None
        if cmd.action is ItemAction.ASSIGN_CATALOG:
            updated = self._assign(item, cmd)
        elif cmd.action is ItemAction.ACCEPT_CUSTOM:
            updated = self._accept_custom(item, cmd)
        else:
            updated = self._edit(item, cmd.changes)
        updated = replace(updated, updated_at=self._clock.now())
        if not await self._items.save(updated):
            raise ResourceNotFoundError
        return updated

    @staticmethod
    def _require_pending(item: RoomItem) -> None:
        if item.status is not ItemStatus.NEEDS_REVIEW:
            raise ItemNotResolvableError("el objeto no está pendiente de revisión")

    def _edit(self, item: RoomItem, changes: Mapping[str, Any]) -> RoomItem:
        updated = item
        edited = False
        for field in _EDITABLE:
            if field in changes and changes[field] != getattr(item, field):
                updated = replace(updated, **{field: changes[field]})
                edited = True
        if "quantity" in changes:  # RN-1: el usuario fija la cantidad → deja de ser aproximada
            entry = self._current_entry(item)
            self._rules.require_quantity(entry, changes["quantity"])
            updated = replace(updated, quantity=Quantity(changes["quantity"], approximate=False))
            edited = True
        if "unit_volume_m3" in changes or "dimensions" in changes:
            updated = self._with_user_volume(updated, changes)
            edited = True
        self._rules.require_volume_cap(updated.quantity.value, updated.unit_volume_m3)
        return replace(updated, user_edited=item.user_edited or edited)

    def _current_entry(self, item: RoomItem) -> CatalogItem | None:
        catalog = self._rules.catalog
        if item.catalog_key is not None and item.catalog_key in catalog:
            return catalog.get(item.catalog_key)
        return None

    def _with_user_volume(self, item: RoomItem, changes: Mapping[str, Any]) -> RoomItem:
        if item.volume_source is VolumeSource.CATALOG:
            raise InvalidInventoryError("el volumen de un objeto de catálogo no se edita")
        given = _user_volume(changes.get("unit_volume_m3"), changes.get("dimensions"))
        if given is None:
            raise InvalidInventoryError("indica un volumen o unas dimensiones")
        volume, dimensions = given
        return replace(
            item, unit_volume_m3=volume, dimensions=dimensions, volume_source=VolumeSource.USER
        )

    def _assign(self, item: RoomItem, cmd: UpdateItemCommand) -> RoomItem:
        self._require_pending(item)
        if cmd.catalog_key is None:
            raise ItemNotResolvableError("falta la clave de catálogo")
        entry = self._rules.entry(cmd.catalog_key)
        changes = cmd.changes
        quantity = min(item.quantity.value, max_quantity_for(entry))
        self._rules.require_volume_cap(quantity, entry.volume_m3)
        return replace(
            item,
            catalog_key=entry.key,
            name=changes.get("name", entry.name),
            category=entry.category,
            quantity=Quantity(quantity, item.quantity.approximate and entry.bulk),
            unit_volume_m3=entry.volume_m3,
            volume_source=VolumeSource.CATALOG,
            dimensions=None,
            fragile=changes.get("fragile", entry.fragile),
            boxable=changes.get("boxable", entry.boxable),
            status=ItemStatus.CONFIRMED,
            catalog_snapshot_version=self._rules.catalog.version,
            user_edited=True,
        )

    def _accept_custom(self, item: RoomItem, cmd: UpdateItemCommand) -> RoomItem:
        self._require_pending(item)
        changes = cmd.changes
        given = _user_volume(changes.get("unit_volume_m3"), changes.get("dimensions"))
        if given is None:  # sin datos nuevos, vale la estimación del modelo si la hay
            if item.unit_volume_m3 is None:
                raise ItemNotResolvableError("faltan las dimensiones o el volumen")
            given = (item.unit_volume_m3, item.dimensions)
        volume, dimensions = given
        self._rules.require_volume_cap(item.quantity.value, volume)
        return replace(
            item,
            catalog_key=None,
            name=changes.get("name", item.name),
            unit_volume_m3=volume,
            dimensions=dimensions,
            volume_source=VolumeSource.USER,
            fragile=changes.get("fragile", item.fragile),
            boxable=changes.get("boxable", item.boxable),
            status=ItemStatus.CONFIRMED,
            catalog_snapshot_version=None,
            user_edited=True,
        )


class DeleteItem:
    def __init__(self, items: ItemRepository) -> None:
        self._items = items

    async def execute(self, owner_id: UUID, item_id: UUID) -> None:
        if not await self._items.delete(owner_id, item_id):
            raise ResourceNotFoundError


# --- Importación de una propuesta de análisis (RN-9) --------------------------------------------


@dataclass(frozen=True)
class ProposalItem:
    """Lo que el cliente devuelve de la propuesta. NO lleva volúmenes: los calcula el backend."""

    catalog_key: str | None
    name: str
    quantity: int
    category: ItemCategory | None = None
    approximate: bool = False
    fragile: bool | None = None
    boxable: bool | None = None
    dimensions: Dimensions | None = None
    notes: str = ""


@dataclass(frozen=True)
class ImportResult:
    outcome: ImportOutcome
    items_without_volume: int  # sin catalogar y sin dimensiones: se guardan sin volumen (aviso)
    volume_clamped: int  # sin catalogar cuyo volumen por dimensiones se acotó (aviso)
    item_ids: tuple[UUID, ...] = ()  # ids creados, alineados 1:1 con la propuesta (mismo orden)


class ImportAnalysisProposal:
    def __init__(
        self,
        items: ItemRepository,
        catalog: CatalogRepository,
        clock: Clock,
        ids: IdGenerator,
        limits: InventoryLimits,
        policy: VolumePolicy,
    ) -> None:
        self._items, self._clock, self._ids, self._limits = items, clock, ids, limits
        self._rules = _ItemRules(catalog, policy)

    async def execute(
        self, owner_id: UUID, room_id: UUID, mode: ImportMode, proposal: Sequence[ProposalItem]
    ) -> ImportResult:
        built = [
            self._build(owner_id, room_id, p) for p in proposal
        ]  # valida TODO antes de escribir
        outcome = await self._items.import_items(
            owner_id, room_id, [b[0] for b in built], mode, self._limits.max_items_per_room
        )
        if outcome is None:
            raise ResourceNotFoundError
        return ImportResult(
            outcome,
            items_without_volume=sum(1 for item, _ in built if item.unit_volume_m3 is None),
            volume_clamped=sum(1 for _, clamped in built if clamped),
            item_ids=tuple(item.id for item, _ in built),
        )

    def _build(self, owner_id: UUID, room_id: UUID, p: ProposalItem) -> tuple[RoomItem, bool]:
        rules, now = self._rules, self._clock.now()
        common: dict[str, Any] = {
            "id": self._ids.new_id(),
            "room_id": room_id,
            "owner_id": owner_id,
            "name": p.name,
            "source": ItemSource.AI,
            "notes": p.notes,
            "user_edited": False,
            "created_at": now,
            "updated_at": now,
        }
        if p.catalog_key is not None and p.catalog_key != OTHER_KEY:
            entry = rules.entry(p.catalog_key)
            rules.require_quantity(entry, p.quantity)
            rules.require_volume_cap(p.quantity, entry.volume_m3)
            item = RoomItem(
                catalog_key=entry.key,
                category=entry.category,
                quantity=Quantity(p.quantity, approximate=p.approximate and entry.bulk),
                unit_volume_m3=entry.volume_m3,
                volume_source=VolumeSource.CATALOG,
                dimensions=None,
                fragile=entry.fragile if p.fragile is None else p.fragile,
                boxable=entry.boxable if p.boxable is None else p.boxable,
                status=ItemStatus.CONFIRMED,
                catalog_snapshot_version=rules.catalog.version,
                **common,
            )
            return item, False
        rules.require_quantity(None, p.quantity)
        volume: Decimal | None = None
        clamped = False
        if p.dimensions is not None:  # RN-2: producto de las dimensiones, acotado
            estimate = volume_from_dimensions(p.dimensions, rules.policy)
            volume, clamped = _round_volume(estimate.value), estimate.clamped
            rules.require_volume_cap(p.quantity, volume)
        item = RoomItem(
            catalog_key=None,
            category=p.category or ItemCategory.OTRO,
            quantity=Quantity(p.quantity, approximate=False),
            unit_volume_m3=volume,
            volume_source=VolumeSource.MODEL_ESTIMATE,  # RN-5
            dimensions=p.dimensions,
            fragile=bool(p.fragile),
            boxable=bool(p.boxable),
            status=ItemStatus.NEEDS_REVIEW,  # RN-5
            catalog_snapshot_version=None,
            **common,
        )
        return item, clamped
