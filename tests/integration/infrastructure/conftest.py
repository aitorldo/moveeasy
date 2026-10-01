"""Imágenes de prueba generadas con Pillow (no se versionan fotos reales)."""

import io

import pytest
from PIL import Image

GPS_IFD = 0x8825
ORIENTATION = 0x0112


@pytest.fixture(params=["asyncio"])
def anyio_backend(request):
    return request.param


def encode(img: Image.Image, fmt: str, **kwargs) -> bytes:
    buf = io.BytesIO()
    img.save(buf, fmt, **kwargs)
    return buf.getvalue()


@pytest.fixture
def make_jpeg():
    def _make(size=(64, 48), exif: Image.Exif | None = None) -> bytes:
        img = Image.effect_noise(size, 60).convert("RGB")
        kwargs = {"exif": exif} if exif is not None else {}
        return encode(img, "JPEG", **kwargs)

    return _make


@pytest.fixture
def gps_exif() -> Image.Exif:
    exif = Image.Exif()
    exif[0x010F] = "CamaraSecreta"  # Make
    gps = exif.get_ifd(GPS_IFD)
    gps[1] = "N"
    gps[2] = (40.0, 25.0, 12.0)
    gps[3] = "W"
    gps[4] = (3.0, 41.0, 30.0)
    return exif
