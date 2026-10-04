"""Spec 06 RN-19: propiedades del plan unificado (hypothesis)."""

from decimal import Decimal

from hypothesis import example, given, settings
from hypothesis import strategies as st

from moveeasy.domain.enums import BoxSize, ContentLevel, ItemCategory, RoomType
from moveeasy.domain.plan_calculator import PlanCalculator, PlanItem, PlanRoom

from .conftest import build_rules

RULES = build_rules()
D = Decimal

# Categorías que descuentan contenido estimado (y una que no): es donde puede fallar la monotonía
categories = st.sampled_from(
    [
        ItemCategory.MENAJE,
        ItemCategory.CRISTALERIA,
        ItemCategory.LIBROS,
        ItemCategory.ROPA,
        ItemCategory.TEXTIL,
        ItemCategory.ELECTRONICA,
        ItemCategory.OTRO,
    ]
)
units = st.decimals(min_value=D("0.0005"), max_value=D("0.09"), places=4)


@st.composite
def plan_items(draw, prefix="i"):
    return PlanItem(
        item_id=f"{prefix}{draw(st.integers(0, 10**6))}",
        catalog_key=draw(
            st.sampled_from([None, "estanteria", "armario_2_puertas", "mesita_noche"])
        ),
        name="objeto",
        quantity=draw(st.integers(1, 60)),
        unit_volume=draw(st.one_of(units, st.none())),
        category=draw(categories),
        fragile=draw(st.booleans()),
        boxable=draw(st.sampled_from([True, True, True, False])),
        provisional=draw(st.booleans()),
        preferred_box=draw(st.sampled_from([None, *BoxSize])),
    )


def total(items, room_type=RoomType.OTRO, level=ContentLevel.NORMAL):
    room = PlanRoom("r", "R", room_type, tuple(items))
    return PlanCalculator().calculate([room], level, RULES, "2.0.0")


def sample(category, quantity, unit, fragile, box, item_id):
    return PlanItem(
        item_id, None, "x", quantity, D(unit), category, fragile, True, preferred_box=box
    )


@settings(max_examples=1500, deadline=None)
@example(  # contraejemplo hallado con el primer diseño (sustituir/restar entre grupos distintos)
    base=[
        sample(ItemCategory.CRISTALERIA, 9, "0.0507", True, BoxSize.GRANDE, "b1"),
        sample(ItemCategory.MENAJE, 8, "0.016", True, None, "b2"),
    ],
    extra=sample(ItemCategory.LIBROS, 3, "0.0102", True, BoxSize.GRANDE, "x1"),
    room_type=RoomType.DESPACHO,
    level=ContentLevel.NORMAL,
)
@example(
    base=[sample(ItemCategory.OTRO, 29, "0.0438", True, BoxSize.MEDIANA, "b1")],
    extra=sample(ItemCategory.LIBROS, 1, "0.0776", False, BoxSize.MEDIANA, "x1"),
    room_type=RoomType.DESPACHO,
    level=ContentLevel.NORMAL,
)
@given(
    base=st.lists(plan_items("b"), max_size=8, unique_by=lambda i: i.item_id),
    extra=plan_items("x"),
    room_type=st.sampled_from(list(RoomType)),
    level=st.sampled_from(list(ContentLevel)),
)
def test_adding_an_object_never_decreases_the_plan_total_volume(base, extra, room_type, level):
    """test_adding_an_object_never_decreases_the_plan_total_volume (RN-19)."""
    if any(i.item_id == extra.item_id for i in base):
        return
    before = total(base, room_type, level)
    after = total([*base, extra], room_type, level)
    assert after.total_volume >= before.total_volume
    assert after.furniture_volume + after.boxed_volume == after.total_volume
