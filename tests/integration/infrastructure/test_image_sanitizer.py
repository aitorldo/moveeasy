import io

import pytest
from PIL import Image, PngImagePlugin

from moveeasy.domain.enums import InvalidImageReason
from moveeasy.domain.exceptions import InvalidImageError
from moveeasy.domain.value_objects import ImageInput
from moveeasy.infrastructure import image_sanitizer
from moveeasy.infrastructure.image_sanitizer import PillowImageSanitizer

from .conftest import GPS_IFD, ORIENTATION, encode

pytestmark = pytest.mark.anyio


async def sanitize(data: bytes, mime: str = "image/jpeg"):
    return await PillowImageSanitizer().sanitize(ImageInput(data, mime))


def decode(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img.load()
    return img


async def test_ca19_exif_including_gps_is_removed(make_jpeg, gps_exif):
    original = make_jpeg(exif=gps_exif)
    assert decode(original).getexif().get_ifd(GPS_IFD)  # precondición: el GPS está

    result = await sanitize(original)

    out = decode(result.data)
    assert len(out.getexif()) == 0
    assert out.getexif().get_ifd(GPS_IFD) == {}
    assert "exif" not in out.info and "icc_profile" not in out.info
    assert b"Exif" not in result.data
    assert b"CamaraSecreta" not in result.data


async def test_ca19_xmp_is_removed():
    info = PngImagePlugin.PngInfo()
    info.add_itxt("XML:com.adobe.xmp", "<x:xmpmeta>GPSLatitude secreta</x:xmpmeta>")
    data = encode(Image.new("RGB", (32, 32), "red"), "PNG", pnginfo=info)
    assert b"secreta" in data

    result = await sanitize(data, "image/png")

    assert b"secreta" not in result.data
    assert b"xmpmeta" not in result.data


async def test_ca19_long_side_is_at_most_2048(make_jpeg):
    result = await sanitize(make_jpeg(size=(4000, 3000)))
    assert (result.width, result.height) == (2048, 1536)
    assert decode(result.data).size == (2048, 1536)


async def test_ca19_portrait_long_side_is_at_most_2048(make_jpeg):
    result = await sanitize(make_jpeg(size=(1000, 3000)))
    assert max(result.width, result.height) == 2048


async def test_ca19_small_image_is_not_enlarged(make_jpeg):
    result = await sanitize(make_jpeg(size=(64, 48)))
    assert (result.width, result.height) == (64, 48)


async def test_ca19_output_is_jpeg(make_jpeg):
    result = await sanitize(make_jpeg())
    assert result.data.startswith(b"\xff\xd8\xff")
    assert decode(result.data).format == "JPEG"


async def test_ca19_exif_orientation_is_applied(make_jpeg):
    exif = Image.Exif()
    exif[ORIENTATION] = 6  # rotar 90º
    result = await sanitize(make_jpeg(size=(40, 20), exif=exif))
    assert (result.width, result.height) == (20, 40)
    assert ORIENTATION not in decode(result.data).getexif()


@pytest.mark.parametrize("fmt", ["PNG", "WEBP"])
async def test_ca19_png_and_webp_with_alpha_become_jpeg(fmt):
    img = Image.new("RGBA", (30, 30), (255, 0, 0, 0))  # totalmente transparente
    mime = {"PNG": "image/png", "WEBP": "image/webp"}[fmt]
    result = await sanitize(encode(img, fmt), mime)
    out = decode(result.data)
    assert out.format == "JPEG" and out.mode == "RGB"
    assert out.getpixel((5, 5))[0] > 240  # transparencia aplanada sobre blanco
    assert min(out.getpixel((5, 5))) > 240


async def test_ca19_cmyk_jpeg_is_supported():
    result = await sanitize(encode(Image.new("CMYK", (20, 20)), "JPEG"))
    assert decode(result.data).mode == "RGB"


async def test_ca19_truncated_image_is_corrupted(make_jpeg):
    data = make_jpeg(size=(300, 300))
    with pytest.raises(InvalidImageError) as exc_info:
        await sanitize(data[: len(data) // 2])
    assert exc_info.value.reason is InvalidImageReason.CORRUPTED


@pytest.mark.parametrize(
    ("data", "mime"),
    [
        (b"\xff\xd8\xff" + b"basura" * 20, "image/jpeg"),
        (b"\x89PNG\r\n\x1a\n" + b"basura" * 20, "image/png"),
        (b"RIFF\x00\x00\x00\x00WEBP" + b"basura" * 20, "image/webp"),
    ],
)
async def test_ca19_garbage_with_valid_signature_is_corrupted(data, mime):
    with pytest.raises(InvalidImageError) as exc_info:
        await sanitize(data, mime)
    assert exc_info.value.reason is InvalidImageReason.CORRUPTED


def test_r03_max_image_pixels_is_bounded_globally():
    assert Image.MAX_IMAGE_PIXELS == image_sanitizer.MAX_IMAGE_PIXELS == 40_000_000


async def test_r03_image_over_pixel_limit_is_corrupted(make_jpeg, monkeypatch):
    monkeypatch.setattr(image_sanitizer, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(InvalidImageError) as exc_info:
        await sanitize(make_jpeg(size=(64, 48)))
    assert exc_info.value.reason is InvalidImageReason.CORRUPTED


async def test_sanitize_runs_in_a_worker_thread(make_jpeg, monkeypatch):
    import threading

    seen = []
    original = PillowImageSanitizer._sanitize

    def spy(data):
        seen.append(threading.current_thread())
        return original(data)

    monkeypatch.setattr(PillowImageSanitizer, "_sanitize", staticmethod(spy))
    await sanitize(make_jpeg())
    assert seen and seen[0] is not threading.main_thread()
