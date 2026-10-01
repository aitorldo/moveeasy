import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from moveeasy.domain.analysis import RawDetection
from moveeasy.infrastructure.config import Settings
from moveeasy.interfaces.api.dependencies import get_vision_analyzer
from moveeasy.main import create_app
from tests.unit.application.fakes import FakeVisionAnalyzer

URL = "/api/v1/rooms/analyze"
API_KEY = "AIza-super-secret-key-1234"

DEFAULT_DETECTIONS = [
    RawDetection("silla", 3, 0.9, None),
    RawDetection("mesa_comedor", 1, 0.6, None),
]


def jpeg_bytes(size=(64, 48)) -> bytes:
    buf = io.BytesIO()
    Image.effect_noise(size, 60).convert("RGB").save(buf, "JPEG")
    return buf.getvalue()


def make_app(analyzer=None, **settings):
    settings.setdefault("app_env", "test")
    app = create_app(Settings(_env_file=None, **settings))
    if analyzer is not None:
        app.dependency_overrides[get_vision_analyzer] = lambda: analyzer
    return app


def make_client(analyzer=None, host="testclient", **settings) -> TestClient:
    app = make_app(analyzer, **settings)
    return TestClient(app, raise_server_exceptions=False, client=(host, 50000))


def post(client, data: bytes, *, mime="image/jpeg", room="salon", name="foto.jpg", **kwargs):
    return client.post(URL, files={"file": (name, data, mime)}, data={"room_type": room}, **kwargs)


@pytest.fixture
def analyzer() -> FakeVisionAnalyzer:
    return FakeVisionAnalyzer(list(DEFAULT_DETECTIONS))


@pytest.fixture
def client(analyzer) -> TestClient:
    return make_client(analyzer)
