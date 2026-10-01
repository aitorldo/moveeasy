from dataclasses import dataclass
from decimal import Decimal

from moveeasy.domain.analysis import DetectedItem, RoomAnalysis
from moveeasy.domain.enums import AnalysisWarning, RoomType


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
