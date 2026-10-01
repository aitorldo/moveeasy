import math
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from moveeasy.domain.constants import (
    ALLOWED_MIME_TYPES,
    HIGH_CONFIDENCE,
    MAX_IMAGE_BYTES,
    VOLUME_PLACES,
)
from moveeasy.domain.enums import ConfidenceLevel, InvalidImageReason
from moveeasy.domain.exceptions import InvalidImageError


@dataclass(frozen=True)
class Volume:
    """Volumen en m³. Precisión completa; solo `rounded()` redondea (para presentar)."""

    value: Decimal

    def __post_init__(self) -> None:
        if not self.value.is_finite() or self.value < 0:
            raise ValueError(f"Volume inválido: {self.value}")

    def __add__(self, other: "Volume") -> "Volume":
        return Volume(self.value + other.value)

    def __mul__(self, factor: int) -> "Volume":
        return Volume(self.value * factor)

    def rounded(self) -> Decimal:
        return self.value.quantize(VOLUME_PLACES, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Confidence:
    value: float

    def __post_init__(self) -> None:
        if math.isnan(self.value) or not 0.0 <= self.value <= 1.0:
            raise ValueError(f"Confidence fuera de rango [0, 1]: {self.value}")

    @property
    def level(self) -> ConfidenceLevel:
        return ConfidenceLevel.ALTA if self.value >= HIGH_CONFIDENCE else ConfidenceLevel.MEDIA


_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _signature_matches(data: bytes, mime_type: str) -> bool:
    if mime_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if mime_type == "image/png":
        return data.startswith(_PNG_SIGNATURE)
    # image/webp
    return data[0:4] == b"RIFF" and data[8:12] == b"WEBP"


@dataclass(frozen=True)
class ImageInput:
    data: bytes
    mime_type: str

    def __post_init__(self) -> None:
        reason = InvalidImageReason
        if len(self.data) == 0:
            raise InvalidImageError(reason.EMPTY)
        if len(self.data) > MAX_IMAGE_BYTES:
            raise InvalidImageError(reason.TOO_LARGE)
        if self.mime_type not in ALLOWED_MIME_TYPES:
            raise InvalidImageError(reason.UNSUPPORTED_TYPE)
        if not _signature_matches(self.data, self.mime_type):
            raise InvalidImageError(reason.SIGNATURE_MISMATCH)
