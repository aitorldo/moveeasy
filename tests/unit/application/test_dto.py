from decimal import Decimal

import pytest

from moveeasy.application.dto import RoomAnalysisResult, SanitizedImage
from moveeasy.domain.analysis import RoomAnalysis
from moveeasy.domain.enums import AnalysisWarning, RoomType
from moveeasy.domain.value_objects import Volume


def test_sanitized_image_valid():
    img = SanitizedImage(data=b"x", width=10, height=20)
    assert (img.data, img.width, img.height) == (b"x", 10, 20)


@pytest.mark.parametrize(
    ("data", "width", "height"),
    [(b"", 10, 10), (b"x", 0, 10), (b"x", 10, 0), (b"x", -1, 10)],
)
def test_sanitized_image_rejects_empty_or_non_positive_dimensions(data, width, height):
    with pytest.raises(ValueError):
        SanitizedImage(data=data, width=width, height=height)


def test_rn02_result_total_is_rounded_half_up():
    analysis = RoomAnalysis(
        room_type=RoomType.SALON,
        items=[],
        total_volume=Volume(Decimal("0.005")),
        catalog_version="1.0.0",
        warnings={AnalysisWarning.NO_ITEMS_DETECTED},
    )
    result = RoomAnalysisResult.from_analysis(analysis)
    assert result.total_volume == Decimal("0.01")
    assert result.items == ()
    assert result.warnings == frozenset({AnalysisWarning.NO_ITEMS_DETECTED})
    assert result.catalog_version == "1.0.0"
    assert result.room_type is RoomType.SALON
