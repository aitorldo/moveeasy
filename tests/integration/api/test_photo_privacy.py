"""Fotos del móvil en la API (spec 10 §5.5, CA-8, CA-9, CA-10, CA-11): solo tests, sin cambiar la
validación existente. Una foto con GPS real no debe llegar con metadatos a Gemini."""

import io
import logging

import pytest
from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
from PIL import Image
from pydantic import SecretStr

from moveeasy.infrastructure.gemini_vision import GeminiVisionAnalyzer
from moveeasy.interfaces.api.dependencies import get_vision_analyzer
from tests.unit.application.fakes import FakeVisionAnalyzer

from .conftest import API_KEY, make_app, make_client, post

GPS_IFD = 0x8825
ORIENTATION = 0x0112
SECRET_MAKE = "CamaraSecretaDelMovil"


def jpeg_with_gps(size=(64, 48), orientation: int | None = None) -> bytes:
    exif = Image.Exif()
    exif[0x010F] = SECRET_MAKE  # Make
    gps = exif.get_ifd(GPS_IFD)
    gps[1], gps[2] = "N", (40.0, 25.0, 12.0)
    gps[3], gps[4] = "W", (3.0, 41.0, 30.0)
    if orientation is not None:
        exif[ORIENTATION] = orientation
    buf = io.BytesIO()
    Image.effect_noise(size, 60).convert("RGB").save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def decode(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


@pytest.fixture
def analyzer():
    return FakeVisionAnalyzer()


@pytest.fixture
def client(analyzer):
    return make_client(analyzer)


# --- CA-9: GPS y EXIF reales fuera antes de llegar al proveedor ---------------------------------


def test_ca9_a_real_gps_jpeg_reaches_the_vision_port_without_metadata(client, analyzer):
    original = jpeg_with_gps()
    assert decode(original).getexif().get_ifd(GPS_IFD)  # precondición: el GPS está

    assert post(client, original).status_code == 200

    sent = analyzer.calls[0][0].data
    assert sent != original
    image = decode(sent)
    assert len(image.getexif()) == 0 and image.getexif().get_ifd(GPS_IFD) == {}
    assert b"Exif" not in sent and SECRET_MAKE.encode() not in sent


class _CapturingModels:
    """Sustituye al SDK de Gemini: guarda exactamente lo que se enviaría al proveedor."""

    def __init__(self):
        self.sent: list[bytes] = []

    async def generate_content(self, *, model, contents, config):
        for part in contents:
            inline = getattr(part, "inline_data", None)
            if inline is not None:
                self.sent.append(inline.data)
        raise genai_errors.ServerError(503, {"error": {"message": "no real", "status": "X"}})


def test_ca9_the_bytes_sent_to_the_gemini_sdk_have_no_exif_or_gps():
    models = _CapturingModels()
    sdk_client = type("C", (), {"aio": type("A", (), {"models": models})()})()

    async def no_sleep(_):
        return None

    app = make_app(FakeVisionAnalyzer(), gemini_api_key=SecretStr(API_KEY))
    app.dependency_overrides[get_vision_analyzer] = lambda: GeminiVisionAnalyzer(
        sdk_client, "gemini-2.5-flash", sleep=no_sleep
    )
    original = jpeg_with_gps()
    TestClient(app, raise_server_exceptions=False).post(
        "/api/v1/rooms/analyze",
        files={"file": ("foto.jpg", original, "image/jpeg")},
        data={"room_type": "salon"},
    )

    assert models.sent, "la imagen no llegó al SDK"
    for payload in models.sent:
        assert payload.startswith(b"\xff\xd8\xff") and payload != original
        assert b"Exif" not in payload and SECRET_MAKE.encode() not in payload
        assert len(decode(payload).getexif()) == 0
        assert decode(payload).getexif().get_ifd(GPS_IFD) == {}


# --- Orientación y dimensiones de punta a punta -------------------------------------------------


def test_exif_orientation_is_applied_before_the_provider(client, analyzer):
    assert post(client, jpeg_with_gps(size=(120, 60), orientation=6)).status_code == 200
    image = analyzer.calls[0][0]
    assert (image.width, image.height) == (60, 120)  # girada: de apaisada a vertical
    assert decode(image.data).size == (60, 120)


def test_a_large_photo_is_scaled_to_at_most_2048_px_and_keeps_its_ratio(client, analyzer):
    assert post(client, jpeg_with_gps(size=(2600, 1300))).status_code == 200
    image = analyzer.calls[0][0]
    assert max(image.width, image.height) <= 2048
    assert image.width / image.height == pytest.approx(2.0, rel=0.01)


# --- Tipo real por contenido (400 / 415, la extensión no decide) ---------------------------------


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "red").save(buf, "PNG")
    return buf.getvalue()


@pytest.mark.parametrize(
    ("data", "mime", "name"),
    [
        (_png(), "image/jpeg", "foto.jpg"),  # PNG declarado como JPEG
        (b"esto no es una imagen " * 20, "image/png", "foto.png"),  # texto declarado como PNG
        (b"%PDF-1.7\n" + b"0" * 200, "image/jpeg", "foto.jpg"),
    ],
)
def test_content_that_does_not_match_what_is_declared_is_400(client, analyzer, data, mime, name):
    r = post(client, data, mime=mime, name=name)
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_IMAGE"
    assert analyzer.calls == []


@pytest.mark.parametrize("mime", ["image/heic", "image/heif"])
def test_heic_and_heif_are_415(client, analyzer, mime):
    r = post(client, b"\x00\x00\x00\x18ftypheic" + b"0" * 60, mime=mime, name="a.heic")
    assert r.status_code == 415 and r.json()["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"
    assert analyzer.calls == []


def test_a_real_png_is_accepted_whatever_its_extension(client, analyzer):
    assert post(client, _png(), mime="image/png", name="foto.jpg").status_code == 200
    assert analyzer.calls[0][0].data.startswith(b"\xff\xd8\xff")


# --- CA-10 / CA-11: el nombre original no llega a ningún sitio -----------------------------------

PERSONAL_NAME = "IMG_Juan_Perez_Calle_Mayor_12.jpg"


def test_ca10_the_original_file_name_is_in_no_log_and_no_response(analyzer, caplog):
    photo = jpeg_with_gps()  # antes de capturar logs: Pillow en DEBUG cuenta al generar la foto
    app = make_app(analyzer, log_level="DEBUG")
    logging.getLogger().addHandler(caplog.handler)  # create_app reconfigura el root logger
    caplog.set_level(logging.DEBUG)
    client = TestClient(app, raise_server_exceptions=False)

    ok = post(client, photo, name=PERSONAL_NAME)
    bad = post(client, b"%PDF-1.7\n" + b"0" * 100, name=PERSONAL_NAME)
    heic = post(
        client, b"\x00\x00\x00\x18ftypheic" + b"0" * 60, mime="image/heic", name=PERSONAL_NAME
    )

    assert (ok.status_code, bad.status_code, heic.status_code) == (200, 400, 415)
    logged = "\n".join(
        r.getMessage() + " " + str(r.args) + " " + str(r.exc_info) for r in caplog.records
    )
    assert caplog.records, "el test no capturó ningún log"
    for forbidden in (PERSONAL_NAME, "Juan_Perez", "Calle_Mayor", SECRET_MAKE):
        assert forbidden not in logged
        assert forbidden not in ok.text + bad.text + heic.text


def test_ca10_the_vision_port_receives_no_file_name(client, analyzer):
    post(client, jpeg_with_gps(), name=PERSONAL_NAME)
    image = analyzer.calls[0][0]
    assert PERSONAL_NAME.encode() not in image.data
    assert not any("Juan" in str(value) for value in vars(image).values())
