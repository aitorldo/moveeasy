"""Spec 06 §5: entidades del inventario (mudanza > habitación > objeto)."""

import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from moveeasy.domain.constants import (
    CATALOG_VOLUME_MAX_M3,
    MAX_BULK_QUANTITY,
    MAX_DIMENSION_CM,
    MAX_NAME_LENGTH,
    MAX_NOTES_LENGTH,
    MIN_QUANTITY,
)
from moveeasy.domain.enums import (
    ItemCategory,
    ItemSource,
    ItemStatus,
    RoomType,
    VolumeSource,
)
from moveeasy.domain.exceptions import InvalidInventoryError
from moveeasy.domain.move_profile import ProfileFields


def _set(obj: object, name: str, value: object) -> None:
    object.__setattr__(obj, name, value)  # único modo de normalizar campos en un frozen


def _has_control_chars(text: str, *, allow_newline: bool = False) -> bool:
    return any(
        unicodedata.category(ch) == "Cc" and not (allow_newline and ch == "\n") for ch in text
    )


def _clean_name(value: object, what: str) -> str:
    """Nombre como TEXTO: se guarda tal cual (un `<script>` es solo un nombre raro)."""
    if not isinstance(value, str):
        raise InvalidInventoryError(f"{what}: debe ser texto")
    name = value.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH or _has_control_chars(name):
        raise InvalidInventoryError(f"{what}: entre 1 y {MAX_NAME_LENGTH} caracteres, sin control")
    return name


@dataclass(frozen=True)
class Quantity:
    """Cantidad de un objeto. `approximate` = estimada por el modelo (franja o recuento
    redondeado); al editarla el usuario deja de serlo (RN-1)."""

    value: int
    approximate: bool

    def __post_init__(self) -> None:
        valid = isinstance(self.value, int) and not isinstance(self.value, bool)
        if not valid or not MIN_QUANTITY <= self.value <= MAX_BULK_QUANTITY:
            raise InvalidInventoryError(
                f"cantidad fuera de [{MIN_QUANTITY}, {MAX_BULK_QUANTITY}]: {self.value!r}"
            )


@dataclass(frozen=True)
class Dimensions:
    """Ancho, fondo y alto en centímetros."""

    width_cm: Decimal
    depth_cm: Decimal
    height_cm: Decimal

    def __post_init__(self) -> None:
        for name in ("width_cm", "depth_cm", "height_cm"):
            raw = getattr(self, name)
            if isinstance(raw, bool) or not isinstance(raw, int | Decimal):
                raise InvalidInventoryError(f"{name}: debe ser numérico")
            value = Decimal(raw)
            if not value.is_finite() or not 0 < value <= MAX_DIMENSION_CM:
                raise InvalidInventoryError(f"{name}: debe estar en (0, {MAX_DIMENSION_CM}] cm")
            _set(self, name, value)

    @property
    def volume_m3(self) -> Decimal:
        return self.width_cm * self.depth_cm * self.height_cm / Decimal(1_000_000)


@dataclass(frozen=True)
class Move:
    id: UUID
    owner_id: UUID
    name: str
    move_date: date | None
    created_at: datetime
    updated_at: datetime
    profile: ProfileFields = ProfileFields()  # spec 13: columnas opcionales, nacen vacías

    def __post_init__(self) -> None:
        _set(self, "name", _clean_name(self.name, "nombre de la mudanza"))


@dataclass(frozen=True)
class Room:
    id: UUID
    move_id: UUID
    owner_id: UUID
    name: str
    room_type: RoomType
    position: int
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        _set(self, "name", _clean_name(self.name, "nombre de la habitación"))
        if (
            isinstance(self.position, bool)
            or not isinstance(self.position, int)
            or self.position < 0
        ):
            raise InvalidInventoryError("posición de la habitación inválida")


@dataclass(frozen=True)
class RoomItem:
    id: UUID
    room_id: UUID
    owner_id: UUID
    catalog_key: str | None
    name: str
    category: ItemCategory
    quantity: Quantity
    unit_volume_m3: Decimal | None  # None solo en objetos sin catalogar y sin dimensiones
    volume_source: VolumeSource
    dimensions: Dimensions | None
    fragile: bool
    boxable: bool
    source: ItemSource
    status: ItemStatus
    notes: str
    catalog_snapshot_version: str | None  # copia de la versión del catálogo (RN-15)
    user_edited: bool  # RN-10: un objeto editado por el usuario no lo reemplaza `replace_ai`
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        _set(self, "name", _clean_name(self.name, "nombre del objeto"))
        if len(self.notes) > MAX_NOTES_LENGTH or _has_control_chars(self.notes, allow_newline=True):
            raise InvalidInventoryError(f"notas: hasta {MAX_NOTES_LENGTH} caracteres, sin control")
        self._check_volume()
        if self.volume_source is VolumeSource.CATALOG and (
            not self.catalog_key or self.unit_volume_m3 is None or not self.catalog_snapshot_version
        ):
            raise InvalidInventoryError("un objeto de catálogo necesita clave, volumen y versión")
        if (
            self.volume_source is VolumeSource.MODEL_ESTIMATE
            and self.status is ItemStatus.CONFIRMED
        ):
            raise InvalidInventoryError("una estimación del modelo no puede estar confirmada")

    def _check_volume(self) -> None:
        volume = self.unit_volume_m3
        if volume is None:
            if self.status is ItemStatus.CONFIRMED:
                raise InvalidInventoryError("un objeto confirmado necesita volumen")
            return
        if not isinstance(volume, Decimal) or not volume.is_finite():
            raise InvalidInventoryError("volumen unitario inválido")
        if not 0 < volume <= CATALOG_VOLUME_MAX_M3:
            raise InvalidInventoryError(f"volumen unitario fuera de (0, {CATALOG_VOLUME_MAX_M3}]")

    @property
    def total_volume(self) -> Decimal:
        if self.unit_volume_m3 is None:
            return Decimal(0)
        return self.unit_volume_m3 * self.quantity.value

    @property
    def is_provisional(self) -> bool:
        return self.status is ItemStatus.NEEDS_REVIEW
