from pydantic import BaseModel

from moveeasy.application.dto import RoomAnalysisResult
from moveeasy.domain.analysis import DetectedItem
from moveeasy.domain.enums import ConfidenceLevel, RoomType


class DimensionsResponse(BaseModel):
    width_cm: str
    depth_cm: str
    height_cm: str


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
    # --- Spec 06 (campos NUEVOS: los anteriores no cambian) ---
    label: str | None = None  # texto del modelo: se muestra SIEMPRE como texto
    category: str | None = None
    approximate: bool = False
    status: str = "confirmed"  # "needs_review" = sin catalogar, lo resuelve el usuario
    volume_source: str | None = None
    unit_volume_exact_m3: str | None = None  # `unit_volume_m3` va a 2 decimales; este, exacto
    unit_volume_known: bool = True
    boxable: bool = False
    dimensions_cm: DimensionsResponse | None = None

    @classmethod
    def from_item(cls, item: DetectedItem) -> "DetectedItemResponse":
        dims = item.dimensions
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
            label=item.label,
            category=item.category.value if item.category else None,
            approximate=item.approximate,
            status="needs_review" if item.needs_review else "confirmed",
            volume_source=item.volume_source.value if item.volume_source else None,
            unit_volume_exact_m3=format(item.unit_volume.value.normalize(), "f"),
            unit_volume_known=item.volume_known,
            boxable=item.boxable,
            dimensions_cm=(
                DimensionsResponse(
                    width_cm=format(dims.width_cm.normalize(), "f"),
                    depth_cm=format(dims.depth_cm.normalize(), "f"),
                    height_cm=format(dims.height_cm.normalize(), "f"),
                )
                if dims
                else None
            ),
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
