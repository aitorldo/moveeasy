from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from moveeasy.domain.analysis import DetectedItem, RoomAnalysis
from moveeasy.domain.enums import (
    AnalysisWarning,
    BoxSize,
    ContentLevel,
    PackingWarning,
    RoomType,
)
from moveeasy.domain.packing import MaterialLine, PackingPlan, RoomPacking


@dataclass(frozen=True)
class SanitizedImage:
    """Imagen ya re-codificada a JPEG y sin metadatos (la produce el saneador)."""

    data: bytes
    width: int
    height: int

    def __post_init__(self) -> None:
        if not self.data:
            raise ValueError("SanitizedImage sin datos")
        if self.width <= 0 or self.height <= 0:
            raise ValueError(f"Dimensiones inválidas: {self.width}x{self.height}")


@dataclass(frozen=True)
class AnalyzeRoomCommand:
    image_bytes: bytes
    declared_mime: str
    room_type: RoomType


@dataclass(frozen=True)
class RoomAnalysisResult:
    room_type: RoomType
    catalog_version: str
    total_volume: Decimal  # ya redondeado a 2 decimales (RN-02)
    items: tuple[DetectedItem, ...]
    warnings: frozenset[AnalysisWarning]

    @classmethod
    def from_analysis(cls, analysis: RoomAnalysis) -> "RoomAnalysisResult":
        return cls(
            room_type=analysis.room_type,
            catalog_version=analysis.catalog_version,
            total_volume=analysis.total_volume.rounded(),
            items=tuple(analysis.items),
            warnings=frozenset(analysis.warnings),
        )


# --- Spec 02 (cajas y materiales) ---------------------------------------------------------------


@dataclass(frozen=True)
class ItemInput:
    catalog_key: str
    quantity: int
    estimated_volume_m3: Decimal | None = None  # solo se usa con `otro`


@dataclass(frozen=True)
class RoomInput:
    label: str
    room_type: RoomType
    items: tuple[ItemInput, ...]


@dataclass(frozen=True)
class EstimatePackingCommand:
    content_level: ContentLevel
    rooms: tuple[RoomInput, ...]


@dataclass(frozen=True)
class PackingPlanResult:
    rooms: tuple[RoomPacking, ...]
    boxes_to_buy: Mapping[BoxSize, int]
    fragile_boxes: int
    materials: tuple[MaterialLine, ...]
    furniture_volume: Decimal  # ya redondeados a 2 decimales (RN-12)
    boxed_volume: Decimal
    total_volume: Decimal
    content_level: ContentLevel
    rules_version: str
    catalog_version: str
    warnings: frozenset[PackingWarning]

    @classmethod
    def from_plan(cls, plan: PackingPlan) -> "PackingPlanResult":
        return cls(
            rooms=plan.rooms,
            boxes_to_buy=plan.boxes_to_buy,
            fragile_boxes=plan.fragile_boxes,
            materials=plan.materials,
            furniture_volume=plan.furniture_volume.rounded(),
            boxed_volume=plan.boxed_volume.rounded(),
            total_volume=plan.total_volume.rounded(),
            content_level=plan.content_level,
            rules_version=plan.rules_version,
            catalog_version=plan.catalog_version,
            warnings=plan.warnings,
        )


@dataclass(frozen=True)
class AccessToken:
    token: str
    expires_in: int  # segundos

    def __repr__(self) -> str:  # el token nunca sale en logs
        return f"AccessToken(expires_in={self.expires_in})"


@dataclass(frozen=True)
class SessionTokens:
    user_id: UUID
    access_token: AccessToken
    refresh_token: str  # valor opaco en claro: solo viaja a la cookie, nunca se guarda ni se loguea
    refresh_expires_at: datetime

    def __repr__(self) -> str:
        return f"SessionTokens(user_id={self.user_id})"


@dataclass(frozen=True)
class QuotaStatus:
    limit: int
    used: int
    resets_at: datetime  # próxima medianoche UTC


class ReservationOutcome(StrEnum):
    """Resultado de reservar una unidad de análisis (spec 03b, RN-3)."""

    GRANTED = "granted"
    USER_EXHAUSTED = "user_exhausted"  # cuota del usuario agotada (RN-6)
    GLOBAL_EXHAUSTED = "global_exhausted"  # tope global agotado (RN-4)


# --- Spec 06 (inventario) -----------------------------------------------------------------------


@dataclass(frozen=True)
class RoomSummary:
    """Resumen de una habitación para la tarjeta de la mudanza (spec 06 §7, GET /moves/{id})."""

    room_id: UUID
    item_count: int  # objetos (líneas), no unidades
    total_volume: Decimal  # exacto; redondear al presentar
    pending_review: int  # objetos `needs_review`


@dataclass(frozen=True)
class ImportOutcome:
    added: int
    replaced: int  # objetos de la IA no editados que se sustituyeron (modo `replace_ai`)
    kept_edited: int  # objetos de la IA editados por el usuario que se respetaron


class CaptchaOutcome(StrEnum):
    """Resultado de verificar un token de captcha (spec 03c §5.3)."""

    PASSED = "passed"
    REJECTED = "rejected"  # token inválido, usado, caducado, acción u host distintos
    UNAVAILABLE = "unavailable"  # servicio caído, timeout o mal configurado


@dataclass(frozen=True)
class PublicConfig:
    """Lo único que `GET /config/public` expone (spec 03c §5.4)."""

    open: bool
    captcha_provider: str | None
    captcha_site_key: str | None
