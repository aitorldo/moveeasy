from pydantic import BaseModel

from moveeasy.application.dto import RoomAnalysisResult
from moveeasy.domain.analysis import DetectedItem
from moveeasy.domain.enums import ConfidenceLevel, RoomType


class DetectedItemResponse(BaseModel):
    catalog_key: str
    name: str
    quantity: int
    unit_volume_m3: str  # decimal como string para no perder precisión
    total_volume_m3: str
    confidence: float
    confidence_level: ConfidenceLevel
    is_estimated: bool
    fragile: bool

    @classmethod
    def from_item(cls, item: DetectedItem) -> "DetectedItemResponse":
        return cls(
            catalog_key=item.catalog_key,
            name=item.name,
            quantity=item.quantity,
            unit_volume_m3=str(item.unit_volume.rounded()),
            total_volume_m3=str(item.total_volume.rounded()),
            confidence=item.confidence.value,
            confidence_level=item.confidence_level,
            is_estimated=item.is_estimated,
            fragile=item.fragile,
        )


class RoomAnalysisResponse(BaseModel):
    room_type: RoomType
    catalog_version: str
    total_volume_m3: str
    items: list[DetectedItemResponse]
    warnings: list[str]

    @classmethod
    def from_result(cls, result: RoomAnalysisResult) -> "RoomAnalysisResponse":
        return cls(
            room_type=result.room_type,
            catalog_version=result.catalog_version,
            total_volume_m3=str(result.total_volume),
            items=[DetectedItemResponse.from_item(i) for i in result.items],
            warnings=sorted(w.value for w in result.warnings),
        )


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
