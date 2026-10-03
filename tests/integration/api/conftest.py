import io
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from moveeasy.domain.analysis import RawDetection
from moveeasy.infrastructure.config import Settings
from moveeasy.interfaces.api.dependencies import get_current_user_id, get_vision_analyzer
from moveeasy.main import create_app
from tests.unit.application.auth_fakes import (
    InMemoryUsageQuotaRepository,
    InMemoryUserRepository,
)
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


TEST_USER_ID = UUID("00000000-0000-0000-0000-0000000000a1")


def make_app(analyzer=None, authenticated=True, **settings):
    """Las specs 01 y 02 se prueban como el usuario `TEST_USER_ID` ya autenticado: la
    autenticación tiene sus propios tests (tests/integration/auth). `authenticated=False` la deja
    activa de verdad."""
    settings.setdefault("app_env", "dev")
    app = create_app(Settings(_env_file=None, **settings))
    if authenticated:
        app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
        # Sin BD: cuota en memoria (la cuota real se prueba en tests/integration/auth/test_quota)
        app.state.usage_quota_repository = InMemoryUsageQuotaRepository()
        app.state.user_repository = InMemoryUserRepository()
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
