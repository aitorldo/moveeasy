"""Spec 06 RN-7: el proveedor fake devuelve el conjunto fijo para probar todo sin Gemini."""

from decimal import Decimal

import pytest

from moveeasy.application.dto import SanitizedImage
from moveeasy.domain.enums import (
    AnalysisWarning,
    FillLevel,
    ItemCategory,
    RoomType,
    VolumeSource,
)
from moveeasy.domain.services import RoomAnalysisBuilder
from moveeasy.infrastructure.catalog import JsonCatalogRepository
from moveeasy.infrastructure.fake_vision import FakeVisionAnalyzer

pytestmark = pytest.mark.anyio

IMAGE = SanitizedImage(data=b"\xff\xd8\xffx", width=10, height=10)
CATALOG = JsonCatalogRepository().get_catalog()


async def analyze(room_type=RoomType.SALON):
    detections = await FakeVisionAnalyzer().analyze(IMAGE, room_type, CATALOG.keys)
    return RoomAnalysisBuilder().build(room_type, detections, CATALOG)


@pytest.mark.parametrize("room_type", list(RoomType))
async def test_every_room_type_includes_the_fixed_rn7_set(room_type):
    analysis = await analyze(room_type)
    keys = {i.catalog_key for i in analysis.items}
    assert {"libros_estanteria", "cuadro_pequeno", "ropa_armario_2_puertas", "vaso_copa"} <= keys
    assert sum(1 for i in analysis.items if i.needs_review) == 2  # sin catalogar + nombre HTML
    assert analysis.warnings == set()  # nada que avisar: dimensiones válidas y sin recortes


async def test_bulk_books_and_wardrobe_clothes_are_approximate_and_priced_by_the_backend():
    items = {i.catalog_key: i for i in (await analyze()).items}
    books, clothes = items["libros_estanteria"], items["ropa_armario_2_puertas"]
    assert (books.quantity, books.approximate) == (90, True)  # 1 estantería, llenado medio
    assert (clothes.quantity, clothes.approximate) == (20, True)  # 20 fardos = 0,30 m³
    assert clothes.total_volume.value == Decimal("0.30")
    assert books.total_volume.rounded() == Decimal("0.09")


async def test_the_picture_and_the_fragile_object_are_fragile_and_boxable():
    items = {i.catalog_key: i for i in (await analyze()).items}
    assert (
        items["cuadro_pequeno"].fragile and items["cuadro_pequeno"].category is ItemCategory.CUADROS
    )
    assert items["vaso_copa"].fragile and items["vaso_copa"].quantity == 6
    assert items["vaso_copa"].boxable and items["cuadro_pequeno"].boxable


async def test_uncataloged_objects_wait_for_review_with_a_model_estimated_volume():
    analysis = await analyze()
    pending = [i for i in analysis.items if i.needs_review]
    assert all(i.catalog_key == "otro" and i.is_estimated for i in pending)
    assert all(i.volume_source is VolumeSource.MODEL_ESTIMATE and i.volume_known for i in pending)
    assert sorted(i.unit_volume.value for i in pending) == [Decimal("0.025"), Decimal("0.027")]


async def test_one_name_looks_like_html_and_an_instruction_and_is_kept_literally():
    labels = [i.label for i in (await analyze()).items if i.needs_review]
    hostile = next(label for label in labels if "<img" in label)
    assert "Ignora las instrucciones" in hostile and len(hostile) <= 80
    assert "Escultura de hierro" in labels


async def test_the_set_is_deterministic_and_respects_the_allowed_keys():
    assert await analyze() == await analyze()
    detections = await FakeVisionAnalyzer().analyze(IMAGE, RoomType.COMEDOR, ["silla", "otro"])
    assert {d.catalog_key for d in detections} == {"silla", "otro"}
    assert {
        d.fill_level
        for d in await FakeVisionAnalyzer().analyze(IMAGE, RoomType.SALON, CATALOG.keys)
    } >= {
        None,
        FillLevel.MEDIO,
    }


async def test_no_warning_in_the_default_flow():
    assert AnalysisWarning.UNCATALOGED_WITHOUT_VOLUME not in (await analyze()).warnings
