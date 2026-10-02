from decimal import Decimal

import pytest

from moveeasy.application.analyze_room import AnalyzeRoom
from moveeasy.application.dto import AnalyzeRoomCommand, RoomAnalysisResult
from moveeasy.application.errors import (
    ApplicationError,
    InvalidVisionResponseError,
    VisionProviderTimeoutError,
    VisionProviderUnavailableError,
)
from moveeasy.domain.analysis import RawDetection
from moveeasy.domain.enums import AnalysisWarning as W
from moveeasy.domain.enums import InvalidImageReason, RoomType
from moveeasy.domain.exceptions import InvalidImageError
from moveeasy.domain.services import RoomAnalysisBuilder

from .fakes import FakeCatalogRepository, FakeImageSanitizer, FakeVisionAnalyzer

pytestmark = pytest.mark.anyio

JPEG = b"\xff\xd8\xff" + b"\x00" * 32


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def catalog_repo(catalog):
    return FakeCatalogRepository(catalog)


def command(data=JPEG, mime="image/jpeg", room=RoomType.SALON):
    return AnalyzeRoomCommand(image_bytes=data, declared_mime=mime, room_type=room)


def make(catalog_repo, detections=None, analyzer_error=None, sanitizer_error=None):
    sanitizer = FakeImageSanitizer(error=sanitizer_error)
    analyzer = FakeVisionAnalyzer(detections, error=analyzer_error)
    return AnalyzeRoom(sanitizer, analyzer, catalog_repo), sanitizer, analyzer


DETECTIONS = [
    RawDetection("silla", 3, 0.9, None),
    RawDetection("mesa_comedor", 1, 0.6, None),
    RawDetection("jacuzzi", 1, 0.8, 1.5),
]


# --- CA-15 -------------------------------------------------------------------------------------


async def test_ca15_result_matches_domain_builder(catalog, catalog_repo):
    use_case, _, _ = make(catalog_repo, DETECTIONS)

    result = await use_case.execute(command())

    expected = RoomAnalysisBuilder().build(RoomType.SALON, DETECTIONS, catalog)
    assert isinstance(result, RoomAnalysisResult)
    assert result == RoomAnalysisResult.from_analysis(expected)
    assert result.items == tuple(expected.items)
    assert result.total_volume == expected.total_volume.rounded() == Decimal("2.90")
    assert result.warnings == frozenset({W.UNKNOWN_KEY_RECLASSIFIED})


async def test_ca15_rn11_result_includes_catalog_version(catalog_repo):
    use_case, _, _ = make(catalog_repo, DETECTIONS)
    assert (await use_case.execute(command())).catalog_version == "1.0.0"


async def test_ca15_analyzer_receives_exactly_catalog_keys(catalog, catalog_repo):
    use_case, _, analyzer = make(catalog_repo, DETECTIONS)

    await use_case.execute(command())

    assert len(analyzer.calls) == 1
    _, _, allowed_keys = analyzer.calls[0]
    assert allowed_keys == catalog.keys
    assert "otro" in allowed_keys


async def test_ca15_analyzer_receives_sanitized_image_and_room_type(catalog_repo):
    use_case, sanitizer, analyzer = make(catalog_repo, DETECTIONS)

    await use_case.execute(command(room=RoomType.COCINA))

    image, room_type, _ = analyzer.calls[0]
    assert image is sanitizer.result  # nunca los bytes originales
    assert room_type is RoomType.COCINA


async def test_ca15_sanitizer_receives_validated_image_input(catalog_repo):
    use_case, sanitizer, _ = make(catalog_repo)

    await use_case.execute(command())

    assert len(sanitizer.calls) == 1
    assert sanitizer.calls[0].data == JPEG
    assert sanitizer.calls[0].mime_type == "image/jpeg"
    assert catalog_repo.calls == 1


async def test_cl06_rn10_no_detections_gives_empty_valid_result(catalog_repo):
    use_case, _, _ = make(catalog_repo, [])

    result = await use_case.execute(command())

    assert result.items == ()
    assert result.total_volume == Decimal("0.00")
    assert result.warnings == frozenset({W.NO_ITEMS_DETECTED})


async def test_6_2_result_does_not_retain_image_bytes(catalog_repo):
    use_case, _, _ = make(catalog_repo, DETECTIONS)
    result = await use_case.execute(command())
    assert JPEG not in repr(result).encode()
    assert not any(isinstance(v, bytes | bytearray) for v in vars(result).values())


# --- CA-16 -------------------------------------------------------------------------------------


async def test_ca16_unavailable_error_propagates_unwrapped(catalog_repo):
    error = VisionProviderUnavailableError()
    use_case, _, _ = make(catalog_repo, analyzer_error=error)

    with pytest.raises(VisionProviderUnavailableError) as exc_info:
        await use_case.execute(command())

    assert exc_info.value is error


@pytest.mark.parametrize("error_type", [VisionProviderTimeoutError, InvalidVisionResponseError])
async def test_ca16_other_provider_errors_propagate_unwrapped(catalog_repo, error_type):
    error = error_type()
    use_case, _, _ = make(catalog_repo, analyzer_error=error)

    with pytest.raises(error_type) as exc_info:
        await use_case.execute(command())

    assert exc_info.value is error


def test_ca16_provider_errors_share_application_base():
    for error_type in (
        VisionProviderUnavailableError,
        VisionProviderTimeoutError,
        InvalidVisionResponseError,
    ):
        assert issubclass(error_type, ApplicationError)


# --- CA-17 -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("data", "mime", "reason"),
    [
        (b"", "image/jpeg", InvalidImageReason.EMPTY),
        (
            b"\xff\xd8\xff" + b"\x00" * (10 * 1024 * 1024),
            "image/jpeg",
            InvalidImageReason.TOO_LARGE,
        ),
        (JPEG, "image/heic", InvalidImageReason.UNSUPPORTED_TYPE),
        (b"%PDF-1.7" + b"\x00" * 32, "image/jpeg", InvalidImageReason.SIGNATURE_MISMATCH),
    ],
)
async def test_ca17_invalid_image_calls_neither_sanitizer_nor_analyzer(
    catalog_repo, data, mime, reason
):
    use_case, sanitizer, analyzer = make(catalog_repo, DETECTIONS)

    with pytest.raises(InvalidImageError) as exc_info:
        await use_case.execute(command(data=data, mime=mime))

    assert exc_info.value.reason is reason
    assert sanitizer.calls == []
    assert analyzer.calls == []
    assert catalog_repo.calls == 0


async def test_6_2_corrupted_from_sanitizer_propagates_and_skips_analyzer(catalog_repo):
    error = InvalidImageError(InvalidImageReason.CORRUPTED)
    use_case, sanitizer, analyzer = make(catalog_repo, DETECTIONS, sanitizer_error=error)

    with pytest.raises(InvalidImageError) as exc_info:
        await use_case.execute(command())

    assert exc_info.value is error
    assert len(sanitizer.calls) == 1
    assert analyzer.calls == []
