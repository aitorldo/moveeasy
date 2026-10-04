"""Constructores de entidades de inventario para los tests con Postgres real."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from moveeasy.domain.enums import (
    ItemCategory,
    ItemSource,
    ItemStatus,
    RoomType,
    VolumeSource,
)
from moveeasy.domain.inventory import Move, Quantity, Room, RoomItem

NOW = datetime(2026, 10, 5, 12, 0, tzinfo=UTC)


def make_move(owner_id: UUID, **kw) -> Move:
    base = {
        "id": uuid4(),
        "owner_id": owner_id,
        "name": "Mudanza",
        "move_date": None,
        "created_at": NOW,
        "updated_at": NOW,
    }
    base.update(kw)
    return Move(**base)


def make_room(owner_id: UUID, move_id: UUID, **kw) -> Room:
    base = {
        "id": uuid4(),
        "move_id": move_id,
        "owner_id": owner_id,
        "name": "Salón",
        "room_type": RoomType.SALON,
        "position": 0,
        "created_at": NOW,
        "updated_at": NOW,
    }
    base.update(kw)
    return Room(**base)


def make_item(owner_id: UUID, room_id: UUID, **kw) -> RoomItem:
    base = {
        "id": uuid4(),
        "room_id": room_id,
        "owner_id": owner_id,
        "catalog_key": "silla",
        "name": "Silla",
        "category": ItemCategory.MUEBLE,
        "quantity": Quantity(2, approximate=False),
        "unit_volume_m3": Decimal("0.20"),
        "volume_source": VolumeSource.CATALOG,
        "dimensions": None,
        "fragile": False,
        "boxable": False,
        "source": ItemSource.MANUAL,
        "status": ItemStatus.CONFIRMED,
        "notes": "",
        "catalog_snapshot_version": "2.0.0",
        "user_edited": False,
        "created_at": NOW,
        "updated_at": NOW,
    }
    base.update(kw)
    return RoomItem(**base)


def pending_item(owner_id: UUID, room_id: UUID, **kw) -> RoomItem:
    """Objeto sin catalogar, sin volumen, pendiente de revisión."""
    base = {
        "catalog_key": None,
        "name": "Cosa rara",
        "category": ItemCategory.OTRO,
        "unit_volume_m3": None,
        "volume_source": VolumeSource.MODEL_ESTIMATE,
        "status": ItemStatus.NEEDS_REVIEW,
        "source": ItemSource.AI,
        "catalog_snapshot_version": None,
    }
    base.update(kw)
    return make_item(owner_id, room_id, **base)
