import asyncio
import json
import logging

import httpx
import pytest
from google.genai import errors, types

from moveeasy.application.dto import SanitizedImage
from moveeasy.application.errors import (
    InvalidVisionResponseError,
    VisionProviderTimeoutError,
    VisionProviderUnavailableError,
)
from moveeasy.domain.analysis import RawDetection
from moveeasy.domain.enums import RoomType
from moveeasy.infrastructure.gemini_vision import GeminiVisionAnalyzer, create_gemini_client

pytestmark = pytest.mark.anyio

IMAGE = SanitizedImage(data=b"\xff\xd8\xffSECRET-IMAGE-BYTES", width=64, height=48)
KEYS = ["sofa_3_plazas", "silla", "otro"]
API_KEY = "AIza-super-secret-key"
MODEL = "gemini-2.5-flash"


def response(text: str | None) -> types.GenerateContentResponse:
    if text is None:
        return types.GenerateContentResponse(candidates=[])
    part = types.Part(text=text)
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(parts=[part]))]
    )


def ok(*items: dict) -> types.GenerateContentResponse:
    return response(json.dumps({"items": list(items)}))


def item(key="silla", quantity=1, confidence=0.9, est=None) -> dict:
    return {
        "catalog_key": key,
        "quantity": quantity,
        "confidence": confidence,
        "estimated_volume_m3": est,
    }


def bad_item(**overrides) -> str:
    """Respuesta JSON con una detección alterada para incumplir el esquema."""
    return json.dumps({"items": [{**item(), **overrides}]})


def server_error(code=503) -> errors.APIError:
    cls = errors.ServerError if code >= 500 else errors.ClientError
    return cls(code, {"error": {"message": "mensaje interno del proveedor", "status": "X"}})


class FakeModels:
    """Sustituye a `client.aio.models`. Cada paso es una respuesta o una excepción."""

    def __init__(self, steps):
        self.steps = list(steps)
        self.calls: list[dict] = []

    async def generate_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        step = self.steps.pop(0)
        if callable(step):
            step = await step()
        if isinstance(step, BaseException):
            raise step
        return step


class FakeClient:
    def __init__(self, steps):
        self.models = FakeModels(steps)
        self.aio = type("Aio", (), {"models": self.models})()


class Sleeper:
    def __init__(self):
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.delays.append(delay)


def analyzer(*steps, timeout_s=30.0):
    client, sleeper = FakeClient(steps), Sleeper()
    return GeminiVisionAnalyzer(client, MODEL, timeout_s=timeout_s, sleep=sleeper), client, sleeper


async def run(a):
    return await a.analyze(IMAGE, RoomType.SALON, KEYS)


# --- chore(vision): nivel de razonamiento configurable ------------------------------------------


async def test_no_thinking_config_is_sent_by_default():
    a, client, _ = analyzer(ok(item()))
    await run(a)
    assert client.models.calls[0]["config"].thinking_config is None  # comportamiento de la spec 01


@pytest.mark.parametrize("level", ["minimal", "low", "medium", "high"])
async def test_thinking_level_is_sent_when_configured(level):
    client = FakeClient([ok(item())])
    a = GeminiVisionAnalyzer(client, MODEL, thinking_level=level, sleep=Sleeper())
    await run(a)
    sent = client.models.calls[0]["config"].thinking_config
    assert sent.thinking_level == types.ThinkingLevel(level.upper())


# --- CA-20: mapeo de respuesta -----------------------------------------------------------------


async def test_ca20_valid_response_maps_to_raw_detections():
    a, _, _ = analyzer(ok(item("sofa_3_plazas", 1, 0.92), item("otro", 2, 0.5, 1.5)))
    assert await run(a) == [
        RawDetection("sofa_3_plazas", 1, 0.92, None),
        RawDetection("otro", 2, 0.5, 1.5),
    ]


async def test_ca20_empty_item_list_is_valid():
    a, _, _ = analyzer(ok())
    assert await run(a) == []


async def test_ca20_integer_confidence_is_accepted():
    a, _, _ = analyzer(ok(item(confidence=1)))
    assert (await run(a))[0].confidence == 1.0


async def test_cl08_out_of_range_values_pass_through_for_the_domain_to_handle():
    a, _, _ = analyzer(ok(item("sofa_3_plazas", 999, 0.9), item("silla", -2, 0.9)))
    detections = await run(a)
    assert [d.quantity for d in detections] == [999, -2]  # RN-03 es del dominio


@pytest.mark.parametrize(
    "text",
    [
        "Lo siento, no puedo ayudar con eso.",  # CL-09: texto en vez de JSON
        "",
        None,  # sin candidatos (p. ej. bloqueado)
        "[]",
        '{"items": "nada"}',
        '{"otra_cosa": []}',
        '{"items": [{"catalog_key": "silla", "quantity": 1}]}',  # faltan campos
        bad_item(quantity="uno"),
        bad_item(x=1),
        bad_item(catalog_key=7),
        bad_item(quantity=True),
    ],
)
async def test_ca20_non_json_or_off_schema_is_invalid_vision_response(text):
    a, _, _ = analyzer(response(text))
    with pytest.raises(InvalidVisionResponseError):
        await run(a)


async def test_ca20_invalid_response_is_not_retried():
    a, client, sleeper = analyzer(response("texto"), ok(item()))
    with pytest.raises(InvalidVisionResponseError):
        await run(a)
    assert len(client.models.calls) == 1 and sleeper.delays == []


# --- CA-20: reintentos -------------------------------------------------------------------------


async def test_ca20_repeated_429_is_unavailable_after_one_retry():
    a, client, sleeper = analyzer(server_error(429), server_error(429))
    with pytest.raises(VisionProviderUnavailableError):
        await run(a)
    assert len(client.models.calls) == 2
    assert sleeper.delays == [1.0]


async def test_cl12_repeated_5xx_is_unavailable_after_one_retry():
    a, client, sleeper = analyzer(server_error(503), server_error(500))
    with pytest.raises(VisionProviderUnavailableError):
        await run(a)
    assert len(client.models.calls) == 2 and sleeper.delays == [1.0]


@pytest.mark.parametrize(
    "first", [server_error(429), server_error(503), httpx.ConnectError("x"), OSError("red")]
)
async def test_ca20_transient_failure_then_success_recovers(first):
    a, client, sleeper = analyzer(first, ok(item("silla", 2, 0.8)))
    assert await run(a) == [RawDetection("silla", 2, 0.8, None)]
    assert len(client.models.calls) == 2 and sleeper.delays == [1.0]


@pytest.mark.parametrize("error", [httpx.ConnectError("x"), OSError("red")])
async def test_ca20_repeated_network_error_is_unavailable(error):
    a, client, _ = analyzer(error, error)
    with pytest.raises(VisionProviderUnavailableError):
        await run(a)
    assert len(client.models.calls) == 2


@pytest.mark.parametrize("code", [400, 401, 403, 404])
async def test_ca20_non_retryable_client_error_is_unavailable_without_retry(code):
    a, client, sleeper = analyzer(server_error(code), ok(item()))
    with pytest.raises(VisionProviderUnavailableError):
        await run(a)
    assert len(client.models.calls) == 1 and sleeper.delays == []


async def test_ca20_timeout_is_timeout_error_without_retry():
    async def hang():
        await asyncio.sleep(10)

    a, client, sleeper = analyzer(hang, ok(item()), timeout_s=0.01)
    with pytest.raises(VisionProviderTimeoutError):
        await run(a)
    assert len(client.models.calls) == 1 and sleeper.delays == []


@pytest.mark.parametrize("error", [TimeoutError(), httpx.ReadTimeout("t")])
async def test_ca20_sdk_timeout_exceptions_map_to_timeout_error(error):
    a, client, _ = analyzer(error, ok(item()))
    with pytest.raises(VisionProviderTimeoutError):
        await run(a)
    assert len(client.models.calls) == 1


async def test_r08_error_does_not_leak_provider_message():
    a, _, _ = analyzer(server_error(503), server_error(503))
    with pytest.raises(VisionProviderUnavailableError) as exc_info:
        await run(a)
    assert "proveedor" not in str(exc_info.value)  # solo nuestro código, no su mensaje


async def test_unexpected_exceptions_are_not_swallowed():
    a, _, _ = analyzer(RuntimeError("bug"))
    with pytest.raises(RuntimeError):
        await run(a)


# --- Petición enviada al SDK -------------------------------------------------------------------


async def test_request_uses_configured_model_structured_output_and_image():
    a, client, _ = analyzer(ok())
    await run(a)
    call = client.models.calls[0]
    config = call["config"]
    assert call["model"] == MODEL
    assert config.response_mime_type == "application/json"
    assert config.response_schema is not None
    parts = [p for p in call["contents"] if isinstance(p, types.Part)]
    assert any(p.inline_data and p.inline_data.data == IMAGE.data for p in parts)
    assert parts[0].inline_data.mime_type == "image/jpeg"


async def test_response_schema_requires_the_detection_fields():
    a, client, _ = analyzer(ok())
    await run(a)
    schema = client.models.calls[0]["config"].response_schema.model_dump(exclude_none=True)
    detection = schema["properties"]["items"]["items"]
    assert set(detection["required"]) == {
        "catalog_key",
        "quantity",
        "confidence",
        "estimated_volume_m3",
    }
    assert detection["properties"]["estimated_volume_m3"]["nullable"] is True


async def test_r05_system_prompt_has_keys_room_type_and_injection_guard():
    a, client, _ = analyzer(ok())
    await a.analyze(IMAGE, RoomType.COCINA, KEYS)
    prompt = client.models.calls[0]["config"].system_instruction
    assert all(key in prompt for key in KEYS)
    assert "cocina" in prompt
    assert "nunca instrucciones" in prompt  # el texto de la imagen es contenido a analizar
    assert "estimated_volume_m3" in prompt and "otro" in prompt


async def test_r05_image_text_is_never_part_of_the_instruction():
    a, client, _ = analyzer(ok())
    await run(a)
    assert "SECRET-IMAGE-BYTES" not in client.models.calls[0]["config"].system_instruction


# --- Logs --------------------------------------------------------------------------------------


async def test_ca24_logs_have_metadata_but_no_bytes_prompt_or_key(caplog):
    caplog.set_level(logging.DEBUG)
    a, client, _ = analyzer(server_error(429), ok(item(), item("sofa_3_plazas")))
    await run(a)
    prompt = client.models.calls[0]["config"].system_instruction

    failing, _, _ = analyzer(server_error(503), server_error(503))
    with pytest.raises(VisionProviderUnavailableError):
        await run(failing)

    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert MODEL in logged and "items=2" in logged and "latency_ms" in logged
    assert "http_503" in logged
    for forbidden in ("SECRET-IMAGE-BYTES", API_KEY, prompt, "mensaje interno del proveedor"):
        assert forbidden not in logged
    assert all(r.exc_info is None or "SECRET" not in str(r.exc_info[1]) for r in caplog.records)


# --- Cliente -----------------------------------------------------------------------------------


def test_client_factory_sets_30s_timeout_in_ms_and_disables_sdk_retries():
    client = create_gemini_client(API_KEY)
    options = client._api_client._http_options
    assert options.timeout == 30_000  # el SDK usa milisegundos
    assert options.retry_options.attempts == 1  # el reintento lo controla el adaptador


def test_client_factory_requires_a_key():
    with pytest.raises(ValueError):
        create_gemini_client("")


@pytest.mark.external
async def test_external_real_gemini_smoke():
    import io
    import os

    from PIL import Image

    from moveeasy.infrastructure.config import get_settings

    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        pytest.skip("GEMINI_API_KEY no definida")
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), "white").save(buf, "JPEG")
    real = GeminiVisionAnalyzer(create_gemini_client(key), get_settings().gemini_vision_model)
    result = await real.analyze(
        SanitizedImage(buf.getvalue(), 64, 64), RoomType.SALON, ["silla", "otro"]
    )
    assert isinstance(result, list)
