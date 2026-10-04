"""Spec 06 RN-16..RN-21 (CA-7, CA-8, CA-13): plan de cajas detallado con dos fuentes.

El cálculo unificado debe dar, para entradas de la spec 02 (sin objetos embalables), EXACTAMENTE
las mismas cifras que el algoritmo original (`Spec02Oracle`); las diferencias solo aparecen con
objetos embalables. El contenido estimado se DESCUENTA del inventariado, nunca se sustituye.
"""

from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from moveeasy.domain.box_allocation import OutsideReason
from moveeasy.domain.enums import (
    BoxSize,
    ContentLevel,
    ItemCategory,
    Material,
    PackingWarning,
    RoomType,
)
from moveeasy.domain.exceptions import PlanTooLargeError
from moveeasy.domain.packing import RoomInventory
from moveeasy.domain.plan_calculator import (
    EstimateStatus,
    PlanCalculator,
    PlanItem,
    PlanRoom,
)

from .conftest import build_rules, inv, room
from .spec02_oracle import Spec02Oracle

D = Decimal
RULES = build_rules()
NORMAL = ContentLevel.NORMAL


def plan_item(item_id, qty=1, unit="0.001", category=ItemCategory.LIBROS, **kw) -> PlanItem:
    base = {
        "item_id": item_id,
        "catalog_key": kw.pop("catalog_key", item_id),
        "name": kw.pop("name", item_id),
        "quantity": qty,
        "unit_volume": None if unit is None else D(unit),
        "category": category,
        "fragile": False,
        "boxable": True,
    }
    base.update(kw)
    return PlanItem(**base)


def furniture(key, qty=1) -> PlanItem:
    """Objeto no embalable del catálogo de la spec 01, tal como lo ve el plan."""
    legacy = inv(key, qty)
    return PlanItem(
        key, key, legacy.name, qty, legacy.unit_volume.value, legacy.category, legacy.fragile, False
    )


def estanteria() -> PlanItem:
    """Estantería (mueble, no embalable): su perfil aporta 0,20 m³ de libros estimados."""
    return PlanItem(
        "e", "estanteria", "Estantería", 1, D("0.80"), ItemCategory.MUEBLE, False, False
    )


def plan_room(items=(), room_type=RoomType.SALON, key="r1", label="Salón") -> PlanRoom:
    return PlanRoom(key, label, room_type, tuple(items))


def calc(*rooms, level=NORMAL, rules=RULES, **kw):
    return PlanCalculator().calculate(list(rooms), level, rules, "2.0.0", **kw)


def to_plan_room(r: RoomInventory, key: str) -> PlanRoom:
    return PlanRoom(
        key,
        r.label,
        r.room_type,
        tuple(
            PlanItem(
                f"{key}-{n}",
                i.catalog_key,
                i.name,
                i.quantity,
                i.unit_volume.value,
                i.category,
                i.fragile,
                False,
                False,
                i.is_estimated,
            )  # fmt: skip
            for n, i in enumerate(r.items)
        ),
    )


# --- RN-19 / CA-13: mismo cálculo que la spec 02 con entradas de la spec 02 ----------------------


def assert_same_as_spec_02(rooms: list[RoomInventory], level=NORMAL):
    old = Spec02Oracle().calculate(rooms, level, RULES, "2.0.0")
    new = calc(*(to_plan_room(r, f"h{n}") for n, r in enumerate(rooms)), level=level)
    for o, n in zip(old.rooms, new.rooms, strict=True):
        assert dict(o.boxes) == dict(n.boxes_by_size), o.label
        assert o.fragile_boxes == n.fragile_boxes
        assert o.content_volume.value == n.content_volume
        assert o.furniture_volume.value == n.furniture_volume
    assert dict(old.boxes_to_buy) == dict(new.boxes_to_buy)
    assert old.fragile_boxes == new.fragile_boxes
    assert old.materials == new.materials
    assert (old.furniture_volume.value, old.boxed_volume.value, old.total_volume.value) == (
        new.furniture_volume, new.boxed_volume, new.total_volume,
    )  # fmt: skip
    assert old.warnings == new.warnings
    assert (old.rules_version, old.catalog_version) == (new.rules_version, new.catalog_version)


def test_estimate_and_plan_share_the_same_calculation_example_a():
    """Ejemplo A de la spec 02 §5.6: dormitorio."""
    dormitorio = room(
        RoomType.DORMITORIO,
        inv("armario_2_puertas"),
        inv("mesita_noche", 2),
        inv("cama_doble"),
        label="Dormitorio",
    )
    assert_same_as_spec_02([dormitorio])


def test_estimate_and_plan_share_the_same_calculation_example_b():
    """Ejemplo B de la spec 02 §5.6: cocina."""
    cocina = room(
        RoomType.COCINA, inv("frigorifico"), inv("lavavajillas"), inv("microondas"), label="Cocina"
    )
    assert_same_as_spec_02([cocina])


def test_example_a_numbers_are_the_ones_of_the_spec():
    dormitorio = room(
        RoomType.DORMITORIO, inv("armario_2_puertas"), inv("mesita_noche", 2), inv("cama_doble")
    )
    plan = calc(to_plan_room(dormitorio, "h0"))
    assert plan.rooms[0].boxes_by_size == {
        BoxSize.PEQUENA: 0,
        BoxSize.MEDIANA: 2,
        BoxSize.GRANDE: 5,
    }
    assert dict(plan.boxes_to_buy) == {BoxSize.PEQUENA: 0, BoxSize.MEDIANA: 3, BoxSize.GRANDE: 6}
    assert plan.total_volume.quantize(D("0.01")) == D("4.40")


@pytest.mark.parametrize("level", list(ContentLevel))
@pytest.mark.parametrize("room_type", list(RoomType))
def test_every_room_type_and_level_matches_the_spec_02_calculation(room_type, level):
    keys = ["armario_2_puertas", "mesita_noche", "frigorifico", "microondas", "silla", "televisor"]
    assert_same_as_spec_02([room(room_type, *(inv(k, 2) for k in keys), label="Hab")], level)


LEGACY_KEYS = [
    "armario_2_puertas",
    "mesita_noche",
    "silla",
    "frigorifico",
    "microondas",
    "televisor",
    "bicicleta",
]


@settings(max_examples=120, deadline=None)
@given(
    levels=st.sampled_from(list(ContentLevel)),
    rooms=st.lists(
        st.tuples(
            st.sampled_from(list(RoomType)),
            st.lists(
                st.tuples(st.sampled_from(LEGACY_KEYS), st.integers(1, 6)),
                max_size=7,
                unique_by=lambda t: t[0],
            ),
        ),
        min_size=1,
        max_size=5,
    ),
)
def test_random_spec_02_inventories_give_identical_figures(levels, rooms):
    inventories = [
        room(rt, *(inv(k, q) for k, q in items), label=f"H{n}")
        for n, (rt, items) in enumerate(rooms)
    ]
    assert_same_as_spec_02(inventories, levels)


# --- RN-16: qué se encaja ------------------------------------------------------------------------


def test_only_boxable_objects_go_into_boxes_the_rest_stays_as_furniture():
    sofa = furniture("armario_2_puertas")  # 1,50 m³, no embalable
    libros = plan_item("libro", 30, "0.001", catalog_key="libro")
    plan = calc(plan_room([sofa, libros], RoomType.OTRO))
    r = plan.rooms[0]
    assert r.furniture_volume == D("1.50")
    assert [line.item_id for b in r.boxes for line in b.lines if line.item_id] == ["libro"]
    assert plan.furniture_volume == D("1.50")


def test_oversized_item_goes_outside_boxes_with_the_reason():
    """test_oversized_item_goes_outside_boxes (RN-16): unidad > capacidad de la caja grande."""
    big = plan_item("impresora_xl", 1, "0.09", ItemCategory.ELECTRONICA, fragile=True)
    plan = calc(plan_room([big], RoomType.OTRO))
    (out,) = plan.rooms[0].outside
    assert (out.item_id, out.reason) == ("impresora_xl", OutsideReason.EXCEEDS_LARGEST_BOX)
    assert plan.rooms[0].furniture_volume == D("0.09")  # sigue contando como volumen aparte


def test_item_without_volume_is_listed_outside_and_counted_as_provisional():
    pending = plan_item("rara", 2, None, ItemCategory.OTRO, provisional=True, catalog_key=None)
    plan = calc(plan_room([pending], RoomType.OTRO))
    assert [(o.item_id, o.reason) for o in plan.rooms[0].outside] == [
        ("rara", OutsideReason.NO_VOLUME)
    ]
    assert (plan.provisional_count, plan.provisional_volume) == (1, D(0))


# --- RN-19: no hay doble contabilización (el estimado se DESCUENTA) ------------------------------


def lines_of(plan, room_index=0):
    return {line.kind.value: line for line in plan.rooms[room_index].estimated_lines}


def real_volume(plan, room_index=0):
    return sum(
        ln.volume for b in plan.rooms[room_index].boxes for ln in b.lines if not ln.estimated
    )


def estimated_volume(plan, room_index=0):
    return sum(ln.volume for b in plan.rooms[room_index].boxes for ln in b.lines if ln.estimated)


def test_wardrobe_and_clothes_items_are_not_double_counted():
    """El armario aporta 0,30 m³ de ropa estimada; 0,20 m³ de ropa inventariada se DESCUENTAN."""
    armario = furniture("armario_2_puertas")
    ropa = plan_item("ropa", 20, "0.010", ItemCategory.ROPA, catalog_key="ropa_armario_2_puertas")
    both = calc(plan_room([armario, ropa], RoomType.OTRO))
    only_wardrobe = calc(plan_room([armario], RoomType.OTRO))
    line = lines_of(both)["ropa"]
    assert line.status is EstimateStatus.DEDUCTED
    assert (line.estimated, line.inventoried, line.remaining) == (D("0.30"), D("0.200"), D("0.100"))
    assert lines_of(only_wardrobe)["ropa"].status is EstimateStatus.ESTIMATED
    # en cajas: 0,200 reales + 0,100 de remanente = 0,300 (no 0,200 + 0,300)
    ropa_total = real_volume(both) + sum(
        ln.volume
        for b in both.rooms[0].boxes
        for ln in b.lines
        if ln.estimated and ln.label == "ropa"
    )
    assert ropa_total == D("0.300")


def test_bookshelf_and_book_items_are_not_double_counted():
    shelf = PlanItem(
        "e", "estanteria", "Estantería", 1, D("0.80"), ItemCategory.MUEBLE, False, False
    )
    libros = plan_item("libros", 90, "0.001", catalog_key="libros_estanteria")
    both = calc(plan_room([shelf, libros], RoomType.OTRO))
    line = lines_of(both)["libros"]
    assert (line.estimated, line.inventoried, line.remaining) == (D("0.20"), D("0.090"), D("0.110"))
    assert line.status is EstimateStatus.DEDUCTED and not line.inventory_exceeds_estimate
    assert real_volume(both) == D("0.090") and estimated_volume(both) >= D("0.110")


def test_inventorying_one_object_no_longer_wipes_the_whole_estimate():
    """Caso H de la comparativa: 6 copas no borran los 0,40 m³ de menaje de una cocina."""
    cocina = [furniture("frigorifico")]
    copas = plan_item("copas", 6, "0.0012", ItemCategory.CRISTALERIA, fragile=True)
    base = calc(plan_room(cocina, RoomType.COCINA))
    with_copas = calc(plan_room([*cocina, copas], RoomType.COCINA))
    line = lines_of(with_copas)["menaje"]
    assert (line.estimated, line.inventoried) == (D("0.40"), D("0.0072"))
    assert line.remaining == D("0.3928")
    assert sum(with_copas.rooms[0].boxes_by_size.values()) >= sum(
        base.rooms[0].boxes_by_size.values()
    )


def test_inventory_exceeding_the_estimate_is_flagged():
    """test_inventory_exceeding_the_estimate_is_flagged: remanente 0 e indicador."""
    shelf = PlanItem(
        "e", "estanteria", "Estantería", 1, D("0.80"), ItemCategory.MUEBLE, False, False
    )
    libros = plan_item("libros", 400, "0.001", catalog_key="libro")  # 0,40 m³ > 0,20 estimados
    plan = calc(plan_room([shelf, libros], RoomType.OTRO))
    line = lines_of(plan)["libros"]
    assert line.inventory_exceeds_estimate is True
    assert (line.remaining, line.inventoried) == (D(0), D("0.400"))
    assert estimated_volume(plan) == 0 or not any(
        ln.label == "libros" for b in plan.rooms[0].boxes for ln in b.lines if ln.estimated
    )
    assert real_volume(plan) == D("0.400")  # el inventario manda: se empaqueta entero


def test_deduction_is_per_room_and_per_kind():
    arm = furniture("armario_2_puertas")
    ropa = plan_item("ropa", 20, "0.015", ItemCategory.ROPA, catalog_key="ropa_armario_2_puertas")
    plan = calc(
        plan_room([arm, ropa], RoomType.OTRO, "a", "A"),
        plan_room([furniture("armario_2_puertas", 1)], RoomType.OTRO, "b", "B"),
    )
    assert lines_of(plan, 0)["ropa"].status is EstimateStatus.DEDUCTED
    assert lines_of(plan, 1)["ropa"].status is EstimateStatus.ESTIMATED  # otra habitación


def test_only_the_matching_kind_is_reduced_other_kinds_keep_their_estimate():
    arm = furniture("armario_2_puertas")
    nightstand = furniture("mesita_noche", 2)  # varios 0,06
    ropa = plan_item("ropa", 20, "0.015", ItemCategory.ROPA, catalog_key="ropa_armario_2_puertas")
    lines = lines_of(calc(plan_room([arm, nightstand, ropa], RoomType.OTRO)))
    assert lines["ropa"].status is EstimateStatus.DEDUCTED
    assert lines["varios"].status is EstimateStatus.ESTIMATED
    assert lines["varios"].remaining == lines["varios"].estimated


def test_an_oversized_boxable_item_does_not_deduct_anything():
    arm = furniture("armario_2_puertas")
    huge = plan_item("ropa_gigante", 1, "0.20", ItemCategory.ROPA)  # no cabe: sale fuera de cajas
    line = lines_of(calc(plan_room([arm, huge], RoomType.OTRO)))["ropa"]
    assert line.status is EstimateStatus.ESTIMATED and line.remaining == line.estimated


def test_categories_without_a_mapping_never_deduct_anything():
    arm = furniture("armario_2_puertas")
    shoes = plan_item("zapatos", 10, "0.007", ItemCategory.CALZADO)
    line = lines_of(calc(plan_room([arm, shoes], RoomType.OTRO)))["ropa"]
    assert line.status is EstimateStatus.ESTIMATED


def test_plan_marks_estimated_and_deducted_lines():
    arm = furniture("armario_2_puertas")
    ropa = plan_item("ropa", 20, "0.015", ItemCategory.ROPA)
    plan = calc(plan_room([arm, ropa], RoomType.DORMITORIO))
    statuses = {ln.kind.value: ln.status for ln in plan.rooms[0].estimated_lines}
    assert statuses == {"ropa": EstimateStatus.DEDUCTED, "textil": EstimateStatus.ESTIMATED}
    # los 0,30 m³ inventariados igualan a la estimación: ya no queda ropa estimada en cajas
    estimated_in_boxes = {ln.label for b in plan.rooms[0].boxes for ln in b.lines if ln.estimated}
    assert estimated_in_boxes == {"textil"}


def test_content_level_scales_the_estimate_before_deducting():
    arm = furniture("armario_2_puertas")
    ropa = plan_item("ropa", 20, "0.010", ItemCategory.ROPA)  # 0,20 m³
    low = lines_of(calc(plan_room([arm, ropa], RoomType.OTRO), level=ContentLevel.MINIMALISTA))
    high = lines_of(calc(plan_room([arm, ropa], RoomType.OTRO), level=ContentLevel.ABUNDANTE))
    assert (low["ropa"].estimated, low["ropa"].remaining) == (D("0.180"), D(0))  # 0,30 × 0,6
    assert (high["ropa"].estimated, high["ropa"].remaining) == (D("0.450"), D("0.250"))


def test_synthetic_lines_inherit_fragility_of_their_kind():
    """Menaje y electrónica son frágiles en la spec 02; libros y ropa, no."""
    cocina = plan_room([furniture("frigorifico")], RoomType.COCINA)
    plan = calc(cocina)
    by_kind = {ln.kind.value: ln for ln in plan.rooms[0].estimated_lines}
    assert by_kind["menaje"].fragile is True and by_kind["varios"].fragile is False
    for box in plan.rooms[0].boxes:
        labels = {ln.label for ln in box.lines if ln.estimated}
        assert box.fragile == (labels == {"menaje"})
    assert plan.fragile_boxes == plan.rooms[0].fragile_boxes == 8


# --- RN-17 / CA-8: reparto determinista y efecto de «delicado» ----------------------------------


def test_packing_allocator_is_deterministic_for_the_whole_plan():
    items = [
        plan_item(f"i{n}", n + 1, "0.002", ItemCategory.JUGUETES, catalog_key=None)
        for n in range(12)
    ]
    items.append(furniture("silla", 3))
    first = calc(plan_room(items), plan_room(items, key="r2", label="Otra"))
    again = calc(
        plan_room(list(reversed(items))), plan_room(list(reversed(items)), key="r2", label="Otra")
    )
    assert first == again


def test_changing_an_object_to_fragile_changes_the_plan_coherently():
    """CA-8: marcar delicado separa el objeto en cajas delicadas."""
    items = lambda fragile: [  # noqa: E731
        plan_item("a", 10, "0.002", ItemCategory.JUGUETES, fragile=fragile),
        plan_item("b", 10, "0.002", ItemCategory.JUGUETES),
    ]
    normal = calc(plan_room(items(False), RoomType.OTRO))
    delicate = calc(plan_room(items(True), RoomType.OTRO))
    assert normal.fragile_boxes == 0 and delicate.fragile_boxes == 1
    assert sum(normal.rooms[0].boxes_by_size.values()) <= sum(
        delicate.rooms[0].boxes_by_size.values()
    )
    assert Material.PAPEL_EMBALAR not in {m.material for m in normal.materials}
    assert Material.PAPEL_EMBALAR in {m.material for m in delicate.materials}


def test_boxes_never_mix_rooms():
    a = plan_room([plan_item("x", 5, "0.001", catalog_key="x")], RoomType.OTRO, "a", "A")
    b = plan_room([plan_item("x", 5, "0.001", catalog_key="x")], RoomType.OTRO, "b", "B")
    plan = calc(a, b)
    assert [bx.room_key for bx in plan.rooms[0].boxes] == ["a"] * len(plan.rooms[0].boxes)
    assert [bx.room_key for bx in plan.rooms[1].boxes] == ["b"] * len(plan.rooms[1].boxes)


# --- Materiales: los objetos embalados no llevan cantoneras -------------------------------------


def test_boxed_fragile_objects_do_not_get_corner_protectors_unboxed_ones_do():
    copas = plan_item("copas", 6, "0.0012", ItemCategory.CRISTALERIA, fragile=True)
    tv = furniture("televisor")  # frágil y no embalable: cantoneras
    only_boxed = {m.material: m.quantity for m in calc(plan_room([copas], RoomType.OTRO)).materials}
    with_tv = {
        m.material: m.quantity for m in calc(plan_room([copas, tv], RoomType.OTRO)).materials
    }
    assert Material.CANTONERA not in only_boxed
    assert with_tv[Material.CANTONERA] == 4  # solo el televisor


# --- RN-20: provisionales ------------------------------------------------------------------------


def test_provisional_objects_enter_the_plan_marked_and_are_reported_apart():
    with_volume = plan_item("p1", 2, "0.01", ItemCategory.OTRO, provisional=True, is_estimated=True,
                            catalog_key=None)  # fmt: skip
    normal = plan_item("n1", 2, "0.01", ItemCategory.OTRO)
    plan = calc(plan_room([with_volume, normal], RoomType.OTRO))
    lines = {ln.item_id: ln for b in plan.rooms[0].boxes for ln in b.lines if ln.item_id}
    assert lines["p1"].provisional is True and lines["n1"].provisional is False
    assert (plan.provisional_count, plan.provisional_volume) == (1, D("0.02"))
    assert PackingWarning.ESTIMATED_ITEMS_INCLUDED in plan.warnings


# --- Casos límite --------------------------------------------------------------------------------


def test_room_without_objects_and_without_base_content_has_no_boxes_and_warns():
    quiet = build_rules(room_base_contents={rt: () for rt in RoomType})
    plan = calc(plan_room([], RoomType.OTRO), rules=quiet)
    assert plan.rooms[0].boxes == () and PackingWarning.EMPTY_PLAN in plan.warnings
    assert PackingWarning.ROOM_WITHOUT_BOXES in plan.warnings


def test_all_fragile_box_is_marked_fragile():
    plan = calc(
        plan_room(
            [plan_item("c", 3, "0.001", ItemCategory.CRISTALERIA, fragile=True)], RoomType.OTRO
        )
    )
    fragile_box = next(b for b in plan.rooms[0].boxes if b.fragile)
    assert fragile_box.fragile_item_ids == ("c",)


def test_room_count_limits_are_the_same_as_spec_02():
    from moveeasy.domain.exceptions import InvalidInventoryError

    with pytest.raises(InvalidInventoryError):
        calc()
    with pytest.raises(InvalidInventoryError):
        calc(*(plan_room(key=f"r{n}", label=f"R{n}") for n in range(31)))


def test_the_box_limit_is_enforced_for_the_whole_plan():
    giant = plan_item("g", 1000, "0.04", ItemCategory.JUGUETES)  # 40 m³ → ~500 cajas
    with pytest.raises(PlanTooLargeError):
        calc(plan_room([giant], RoomType.OTRO), max_boxes=100)
    assert calc(plan_room([giant], RoomType.OTRO), max_boxes=100_000).rooms[0].boxes
