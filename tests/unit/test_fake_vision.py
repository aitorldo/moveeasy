"""FakeVisionAnalyzer: respuestas fijas para dev, sin red ni API key (spec deployment, CA-2)."""

import socket

import pytest

from moveeasy.application.dto import SanitizedImage
from moveeasy.domain.enums import RoomType
from moveeasy.domain.services import RoomAnalysisBuilder
from moveeasy.infrastructure.catalog import JsonCatalogRepository
from moveeasy.infrastructure.fake_vision import FakeVisionAnalyzer

pytestmark = pytest.mark.anyio

IMAGE = SanitizedImage(data=b"\xff\xd8\xffx", width=10, height=10)


@pytest.fixture
def catalog():
    return JsonCatalogRepository().get_catalog()


@pytest.mark.parametrize("room_type", list(RoomType))
async def test_returns_non_empty_deterministic_detections_for_every_room_type(catalog, room_type):
    fake = FakeVisionAnalyzer()
    first = await fake.analyze(IMAGE, room_type, catalog.keys)
    second = await fake.analyze(IMAGE, room_type, catalog.keys)
    assert first and first == second


@pytest.mark.parametrize("room_type", list(RoomType))
async def test_detections_only_use_allowed_keys_and_build_without_warnings(catalog, room_type):
    detections = await FakeVisionAnalyzer().analyze(IMAGE, room_type, catalog.keys)
    assert all(d.catalog_key in catalog for d in detections)
    analysis = RoomAnalysisBuilder().build(room_type, detections, catalog)
    assert analysis.warnings == set()
    assert analysis.items and analysis.total_volume.value > 0


async def test_detections_respect_the_allowed_keys_given(catalog):
    detections = await FakeVisionAnalyzer().analyze(IMAGE, RoomType.SALON, ["silla", "otro"])
    assert all(d.catalog_key in {"silla", "otro"} for d in detections)


async def test_does_not_touch_the_network(monkeypatch, catalog):
    def no_network(*args, **kwargs):
        raise AssertionError("el fake no debe abrir sockets")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    assert await FakeVisionAnalyzer().analyze(IMAGE, RoomType.COCINA, catalog.keys)


async def test_ignores_the_image_content(catalog):
    other = SanitizedImage(data=b"\xff\xd8\xffotra", width=99, height=1)
    fake = FakeVisionAnalyzer()
    assert await fake.analyze(IMAGE, RoomType.SALON, catalog.keys) == await fake.analyze(
        other, RoomType.SALON, catalog.keys
    )
