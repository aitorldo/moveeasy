import json
import logging
from decimal import Decimal

import pytest
from google.genai import errors as genai_errors
from pydantic import SecretStr

from moveeasy.application.errors import (
    InvalidVisionResponseError,
    VisionProviderTimeoutError,
    VisionProviderUnavailableError,
)
from moveeasy.domain.enums import RoomType
from moveeasy.infrastructure.gemini_vision import GeminiVisionAnalyzer
from tests.unit.application.fakes import FakeVisionAnalyzer

from .conftest import API_KEY, URL, jpeg_bytes, make_app, make_client, post

MB = 1024 * 1024


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["x-content-type-options"] == "nosniff"


# --- CA-21 -------------------------------------------------------------------------------------


# Respuesta de la spec 01 §8 (formato anterior a la spec 06): TODOS estos campos deben seguir
# existiendo con los mismos valores. La spec 06 solo AÑADE campos (CA-14).
SPEC_01_RESPONSE = {
    "room_type": "salon",
    "catalog_version": "2.0.0",  # semver del catálogo ampliado (spec 06); el campo no cambia
    "total_volume_m3": "1.40",
    "items": [
        {
            "catalog_key": "mesa_comedor",
            "name": "Mesa de comedor",
            "quantity": 1,
            "unit_volume_m3": "0.80",
            "total_volume_m3": "0.80",
            "confidence": 0.6,
            "confidence_level": "media",
            "is_estimated": False,
            "fragile": False,
        },
        {
            "catalog_key": "silla",
            "name": "Silla",
            "quantity": 3,
            "unit_volume_m3": "0.60",
            "total_volume_m3": "0.60",
            "confidence": 0.9,
            "confidence_level": "alta",
            "is_estimated": False,
            "fragile": False,
        },
    ],
    "warnings": [],
}
SPEC_01_RESPONSE["items"][1]["unit_volume_m3"] = "0.20"


def test_analyze_response_keeps_existing_fields(client, analyzer):
    """test_analyze_response_keeps_existing_fields (CA-14): los contratos solo crecen."""
    body = post(client, jpeg_bytes()).json()
    for key in ("room_type", "catalog_version", "total_volume_m3", "warnings"):
        assert body[key] == SPEC_01_RESPONSE[key], key
    assert set(SPEC_01_RESPONSE) <= set(body)
    for old, new in zip(SPEC_01_RESPONSE["items"], body["items"], strict=True):
        assert {k: new[k] for k in old} == old  # cada campo anterior, con su valor
        assert set(old) < set(new)  # y la respuesta trae campos nuevos


def test_ca21_valid_request_returns_200_with_the_spec_06_additions(client, analyzer):
    r = post(client, jpeg_bytes())
    assert r.status_code == 200
    mesa, silla = r.json()["items"]
    assert (mesa["label"], mesa["category"], mesa["status"]) == (None, "mueble", "confirmed")
    assert silla["category"] == "mueble" and silla["approximate"] is False
    assert (silla["volume_source"], silla["unit_volume_exact_m3"]) == ("catalog", "0.2")
    assert (silla["unit_volume_known"], silla["boxable"], silla["dimensions_cm"]) == (
        True,
        False,
        None,
    )


def test_ca21_volumes_are_decimal_strings(client):
    body = post(client, jpeg_bytes()).json()
    for value in (body["total_volume_m3"], body["items"][0]["unit_volume_m3"]):
        assert isinstance(value, str) and Decimal(value) >= 0


def test_ca21_analyzer_gets_sanitized_jpeg_room_type_and_catalog_keys(client, analyzer):
    post(client, jpeg_bytes(), room="cocina")
    image, room_type, keys = analyzer.calls[0]
    assert image.data.startswith(b"\xff\xd8\xff")
    assert room_type is RoomType.COCINA
    # 32 entradas de la spec 01 + 39 de la spec 06
    assert "otro" in keys and "sofa_3_plazas" in keys and len(keys) == 71


def test_ca21_warnings_are_listed(analyzer):
    analyzer.detections = []
    r = post(make_client(analyzer), jpeg_bytes())  # CL-06
    assert r.status_code == 200
    assert r.json()["warnings"] == ["NO_ITEMS_DETECTED"]
    assert r.json()["total_volume_m3"] == "0.00"


def test_content_type_with_parameters_and_uppercase_is_accepted(client):
    assert post(client, jpeg_bytes(), mime="IMAGE/JPEG; charset=binary").status_code == 200


# --- CA-22: casos límite -----------------------------------------------------------------------


def test_cl01_empty_file_is_400_invalid_image(client, analyzer):
    assert_error(post(client, b""), 400, "INVALID_IMAGE")
    assert analyzer.calls == []


def test_cl02_pdf_named_jpg_is_400_invalid_image(client, analyzer):
    r = post(client, b"%PDF-1.7\n" + b"0" * 200, mime="image/jpeg", name="foto.jpg")
    assert_error(r, 400, "INVALID_IMAGE")
    assert analyzer.calls == []


def test_cl03_heic_is_415_unsupported_media_type(client, analyzer):
    r = post(client, b"\x00\x00\x00\x18ftypheic" + b"0" * 50, mime="image/heic", name="a.heic")
    assert_error(r, 415, "UNSUPPORTED_MEDIA_TYPE")
    assert analyzer.calls == []


def test_file_part_without_content_type_is_415(client, analyzer):
    boundary = "xBOUNDARYx"
    body = (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="room_type"\r\n\r\nsalon\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.jpg"\r\n\r\n'
        ).encode()
        + jpeg_bytes()
        + f"\r\n--{boundary}--\r\n".encode()
    )
    r = client.post(
        URL, content=body, headers={"content-type": f"multipart/form-data; boundary={boundary}"}
    )
    assert_error(r, 415, "UNSUPPORTED_MEDIA_TYPE")
    assert analyzer.calls == []


def test_cl04_12mb_image_is_413_image_too_large(client, analyzer):
    r = post(client, b"\xff\xd8\xff" + b"\x00" * (12 * MB))
    assert_error(r, 413, "IMAGE_TOO_LARGE")
    assert analyzer.calls == []


def test_ca17_a_valid_photo_of_exactly_the_max_size_crosses_the_guard_and_is_analyzed(
    client, analyzer
):
    """Spec 10 CA-17: la foto más grande que acepta el servidor (10 MB) más el multipart cabe en el
    tope de petición (11 MiB) y llega al análisis. Los bytes tras el EOI de un JPEG se ignoran."""
    from moveeasy.domain.constants import MAX_IMAGE_BYTES

    photo = jpeg_bytes()
    padded = photo + b"\x00" * (MAX_IMAGE_BYTES - len(photo))
    assert len(padded) == MAX_IMAGE_BYTES
    r = post(client, padded)
    assert r.status_code == 200, r.text
    assert analyzer.calls[0][0].data.startswith(b"\xff\xd8\xff")


def test_ca17_one_byte_over_the_max_photo_size_is_413(client, analyzer):
    from moveeasy.domain.constants import MAX_IMAGE_BYTES

    photo = jpeg_bytes()
    r = post(client, photo + b"\x00" * (MAX_IMAGE_BYTES + 1 - len(photo)))
    assert_error(r, 413, "IMAGE_TOO_LARGE")
    assert analyzer.calls == []


def test_ca22_image_between_10_and_11mb_is_413_from_domain(client, analyzer):
    r = post(client, b"\xff\xd8\xff" + b"\x00" * (10 * MB + MB // 2))
    assert_error(r, 413, "IMAGE_TOO_LARGE")
    assert analyzer.calls == []


def test_cl13_invalid_room_type_is_422(client, analyzer):
    assert_error(post(client, jpeg_bytes(), room="garaje"), 422, "VALIDATION_ERROR")
    assert analyzer.calls == []


def test_ca22_missing_file_is_422(client):
    assert_error(client.post(URL, data={"room_type": "salon"}), 422, "VALIDATION_ERROR")


def test_ca22_missing_room_type_is_422(client):
    r = client.post(URL, files={"file": ("a.jpg", jpeg_bytes(), "image/jpeg")})
    assert_error(r, 422, "VALIDATION_ERROR")


def test_ca22_file_sent_as_plain_field_is_422(client):
    assert_error(
        client.post(URL, data={"file": "texto", "room_type": "salon"}), 422, "VALIDATION_ERROR"
    )


def test_corrupted_image_from_sanitizer_is_400(client, analyzer):
    r = post(client, b"\xff\xd8\xff" + b"basura" * 30)
    assert_error(r, 400, "INVALID_IMAGE")
    assert analyzer.calls == []


def test_get_on_analyze_is_405_in_common_format(client):
    r = client.get(URL)
    assert_error(r, 405, "METHOD_NOT_ALLOWED")
    assert "POST" in r.headers["allow"]


# --- Errores del proveedor (§8) ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (VisionProviderUnavailableError("x"), 503, "VISION_UNAVAILABLE"),
        (VisionProviderTimeoutError("x"), 504, "VISION_TIMEOUT"),
        (InvalidVisionResponseError("x"), 502, "VISION_BAD_RESPONSE"),
    ],
)
def test_provider_errors_map_to_http_and_code(error, status, code):
    client = make_client(FakeVisionAnalyzer(error=error))
    assert_error(post(client, jpeg_bytes()), status, code)


# --- CA-23 -------------------------------------------------------------------------------------

FORBIDDEN = (
    "Traceback",
    'File "',
    "VisionProvider",
    "InvalidImageError",
    "InvalidVisionResponseError",
    "ApplicationError",
    "DomainError",
    "Exception",
    "detalle secreto del proveedor",
    "moveeasy.",
    "SIGNATURE_MISMATCH",
    "CORRUPTED",
)


def error_responses():
    secret = "detalle secreto del proveedor " + API_KEY
    boom = type("InternalBoom", (RuntimeError,), {})
    yield (
        make_client(FakeVisionAnalyzer(error=VisionProviderUnavailableError(secret))),
        jpeg_bytes(),
    )
    yield make_client(FakeVisionAnalyzer(error=VisionProviderTimeoutError(secret))), jpeg_bytes()
    yield make_client(FakeVisionAnalyzer(error=InvalidVisionResponseError(secret))), jpeg_bytes()
    yield make_client(FakeVisionAnalyzer(error=boom(secret))), jpeg_bytes()  # 500 inesperado
    yield make_client(FakeVisionAnalyzer()), b""
    yield make_client(FakeVisionAnalyzer()), b"%PDF" + b"0" * 50
    yield make_client(FakeVisionAnalyzer()), b"\xff\xd8\xff" + b"basura" * 30


def test_ca23_no_error_response_leaks_internals():
    seen = 0
    for client, data in error_responses():
        r = post(client, data)
        assert r.status_code >= 400
        assert set(r.json()) == {"error"}
        for forbidden in (*FORBIDDEN, API_KEY, "InternalBoom"):
            assert forbidden not in r.text, (r.status_code, forbidden)
        seen += 1
    assert seen == 7


def test_ca23_unexpected_exception_is_generic_500():
    class Boom(RuntimeError):
        pass

    client = make_client(FakeVisionAnalyzer(error=Boom("secreto interno")))
    r = post(client, jpeg_bytes())
    assert_error(r, 500, "INTERNAL_ERROR")
    assert "secreto interno" not in r.text


# --- CA-24 -------------------------------------------------------------------------------------


class _RecordingModels:
    def __init__(self, error):
        self.error = error

    async def generate_content(self, **kwargs):
        raise self.error


def _gemini_failing_with_key_in_message():
    message = {"error": {"message": f"clave inválida {API_KEY}", "status": "X"}}
    error = genai_errors.ServerError(503, message)
    models = _RecordingModels(error)
    client = type("C", (), {"aio": type("A", (), {"models": models})()})()

    async def no_sleep(_):
        return None

    return GeminiVisionAnalyzer(client, "gemini-2.5-flash", sleep=no_sleep)


def test_ca24_logs_never_contain_image_bytes_or_api_key(caplog):
    marker = b"PRIVATE-PHOTO-MARKER"
    valid = jpeg_bytes()
    app = make_app(FakeVisionAnalyzer(), gemini_api_key=SecretStr(API_KEY), log_level="DEBUG")
    logging.getLogger().addHandler(caplog.handler)  # create_app reconfigura el root logger
    caplog.set_level(logging.DEBUG)
    from fastapi.testclient import TestClient

    from moveeasy.interfaces.api.dependencies import get_vision_analyzer

    client = TestClient(app, raise_server_exceptions=False)
    post(client, valid)  # 200
    post(client, b"\xff\xd8\xff" + marker * 5)  # 400 corrupta
    post(client, b"")  # 400 vacía
    post(client, valid, room="garaje")  # 422
    app.dependency_overrides[get_vision_analyzer] = _gemini_failing_with_key_in_message
    post(client, valid)  # 503 con la clave dentro del mensaje del proveedor

    logged = "\n".join(
        r.getMessage() + " " + str(r.args) + " " + str(r.exc_info) for r in caplog.records
    )
    assert "vision_error" in logged  # el camino de error sí registró algo
    for forbidden in (
        API_KEY,
        marker.decode(),
        "PRIVATE-PHOTO",
        repr(valid[:30]),
        "clave inválida",
    ):
        assert forbidden not in logged
    assert str(valid[:20]) not in logged


# --- Wiring (decisión 3) -----------------------------------------------------------------------


def test_dev_without_override_uses_the_fake_vision_and_needs_no_key_nor_network():
    r = post(make_client(), jpeg_bytes(), room="salon")  # sin override ni GEMINI_API_KEY
    assert r.status_code == 200
    body = r.json()
    assert body["items"] and body["warnings"] == []
    assert {i["catalog_key"] for i in body["items"]} >= {"sofa_3_plazas"}


def test_dev_fake_vision_still_validates_the_image_first():
    assert_error(post(make_client(), b""), 400, "INVALID_IMAGE")


def test_dev_app_starts_without_api_key_and_health_works():
    assert make_client().get("/health").status_code == 200


def test_json_response_is_valid_json_with_unicode(client):
    r = post(client, jpeg_bytes())
    assert json.loads(r.text)["items"][0]["name"] == "Mesa de comedor"
