from dataclasses import dataclass, field

from moveeasy.domain.enums import (
    AnalysisWarning,
    ConfidenceLevel,
    FillLevel,
    ItemCategory,
    RoomType,
    VolumeSource,
)
from moveeasy.domain.inventory import Dimensions
from moveeasy.domain.value_objects import Confidence, Volume


@dataclass(frozen=True)
class RawDetection:
    """Detección sin validar, tal como la construye infraestructura desde el modelo.

    Los cinco últimos campos son del esquema ampliado de la spec 06 (RN-1). Con `label = None` es
    una detección en el formato de la spec 01 y se trata con sus reglas (RN-06: un `otro` sin
    volumen estimado se descarta); con `label` informado se aplican las reglas de la spec 06.
    """

    catalog_key: str
    quantity: int
    confidence: float
    estimated_volume_m3: float | None
    label: str | None = None
    category: ItemCategory | None = None
    fill_level: FillLevel | None = None
    fragile: bool | None = None
    dimensions_cm: tuple[float, float, float] | None = None  # ancho, fondo, alto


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
    # --- Spec 06 (aditivos) ---
    label: str | None = None  # texto del modelo, ya limpio: se trata SIEMPRE como texto
    category: ItemCategory | None = None
    approximate: bool = False  # cantidad aproximada (franja de llenado o recuento redondeado)
    needs_review: bool = False  # sin catalogar: lo resuelve el usuario (RN-5)
    volume_known: bool = True  # False: sin catalogar y sin dimensiones (RN-2)
    volume_source: VolumeSource | None = None
    dimensions: Dimensions | None = None
    boxable: bool = False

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
