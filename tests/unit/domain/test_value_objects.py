from decimal import Decimal

import pytest

from moveeasy.domain.constants import MAX_IMAGE_BYTES
from moveeasy.domain.enums import InvalidImageReason as Reason
from moveeasy.domain.exceptions import InvalidImageError
from moveeasy.domain.value_objects import Confidence, ImageInput, Volume

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
WEBP = b"RIFF\x24\x00\x00\x00WEBP" + b"\x00" * 16


@pytest.mark.parametrize(
    ("data", "mime"),
    [(JPEG, "image/jpeg"), (PNG, "image/png"), (WEBP, "image/webp")],
)
def test_ca13_accepts_valid_images(data, mime):
    img = ImageInput(data, mime)
    assert img.data == data
    assert img.mime_type == mime


def test_ca13_rejects_empty_bytes():
    with pytest.raises(InvalidImageError) as e:
        ImageInput(b"", "image/jpeg")
    assert e.value.reason is Reason.EMPTY


def test_ca13_size_boundary_exactly_max_is_accepted():
    ImageInput(JPEG + b"\x00" * (MAX_IMAGE_BYTES - len(JPEG)), "image/jpeg")


def test_ca13_rejects_over_max_bytes():
    with pytest.raises(InvalidImageError) as e:
        ImageInput(JPEG + b"\x00" * (MAX_IMAGE_BYTES - len(JPEG) + 1), "image/jpeg")
    assert e.value.reason is Reason.TOO_LARGE


@pytest.mark.parametrize("mime", ["image/heic", "application/pdf", "image/gif", "IMAGE/JPEG", ""])
def test_ca13_rejects_unsupported_mime(mime):
    with pytest.raises(InvalidImageError) as e:
        ImageInput(JPEG, mime)
    assert e.value.reason is Reason.UNSUPPORTED_TYPE


@pytest.mark.parametrize(
    ("data", "mime"),
    [
        (b"%PDF-1.4 " + b"\x00" * 16, "image/jpeg"),  # CL-02: PDF disfrazado
        (PNG, "image/jpeg"),
        (JPEG, "image/png"),
        (JPEG, "image/webp"),
        (b"RIFF\x24\x00\x00\x00WAVE" + b"\x00" * 16, "image/webp"),
        (b"\xff\xd8" + b"\x00" * 16, "image/jpeg"),  # firma truncada
        (b"RIFF", "image/webp"),
    ],
)
def test_ca13_rejects_signature_mismatch(data, mime):
    with pytest.raises(InvalidImageError) as e:
        ImageInput(data, mime)
    assert e.value.reason is Reason.SIGNATURE_MISMATCH


def test_ca13_check_order_size_before_mime_before_signature():
    big_pdf = b"%PDF" + b"\x00" * MAX_IMAGE_BYTES
    with pytest.raises(InvalidImageError) as e:
        ImageInput(big_pdf, "application/pdf")
    assert e.value.reason is Reason.TOO_LARGE
    with pytest.raises(InvalidImageError) as e:
        ImageInput(b"%PDF", "application/pdf")
    assert e.value.reason is Reason.UNSUPPORTED_TYPE


def test_invalid_image_error_has_reason_and_readable_message():
    err = InvalidImageError(Reason.CORRUPTED)
    assert err.reason is Reason.CORRUPTED
    assert "CORRUPTED" in str(err)


@pytest.mark.parametrize("value", [0.0, 0.39, 0.4, 0.7, 1.0])
def test_confidence_accepts_range(value):
    assert Confidence(value).value == value


@pytest.mark.parametrize("value", [-0.01, 1.01, float("nan"), float("inf")])
def test_confidence_out_of_range_raises(value):
    with pytest.raises(ValueError, match="Confidence"):
        Confidence(value)


def test_volume_rejects_negative():
    with pytest.raises(ValueError, match="Volume"):
        Volume(Decimal("-0.01"))


def test_volume_zero_is_allowed_and_arithmetic_keeps_precision():
    assert Volume(Decimal("0")).value == 0
    total = Volume(Decimal("0.1")) + Volume(Decimal("0.2"))
    assert total.value == Decimal("0.3")
    assert (Volume(Decimal("0.15")) * 3).value == Decimal("0.45")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0.005", "0.01"),  # CA-12
        ("0.004", "0.00"),
        ("1.005", "1.01"),
        ("2.675", "2.68"),
        ("3.30", "3.30"),
    ],
)
def test_ca12_rounded_is_half_up_two_decimals(raw, expected):
    assert Volume(Decimal(raw)).rounded() == Decimal(expected)
