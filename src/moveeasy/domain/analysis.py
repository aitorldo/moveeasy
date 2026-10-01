from dataclasses import dataclass, field

from moveeasy.domain.enums import AnalysisWarning, ConfidenceLevel, RoomType
from moveeasy.domain.value_objects import Confidence, Volume


@dataclass(frozen=True)
class RawDetection:
    """Detección sin validar, tal como la construye infraestructura desde el modelo."""

    catalog_key: str
    quantity: int
    confidence: float
    estimated_volume_m3: float | None


@dataclass(frozen=True)
class DetectedItem:
    catalog_key: str
    name: str
    quantity: int
    unit_volume: Volume
    confidence: Confidence
    confidence_level: ConfidenceLevel
    is_estimated: bool
    fragile: bool

    @property
    def total_volume(self) -> Volume:
        return self.unit_volume * self.quantity


@dataclass(frozen=True)
class RoomAnalysis:
    room_type: RoomType
    items: list[DetectedItem]
    total_volume: Volume  # exacto; usar `.rounded()` al presentar (RN-02)
    catalog_version: str
    warnings: set[AnalysisWarning] = field(default_factory=set)
