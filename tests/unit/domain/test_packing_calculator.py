"""PackingCalculator: RN-01..RN-24 y CA-01..CA-12 de la spec 02."""

from dataclasses import FrozenInstanceError

import pytest

from moveeasy.domain.enums import (
    BoxSize,
    ContentKind,
    ContentLevel,
    ItemCategory,
    Material,
    MaterialUnit,
    PackingWarning,
    RoomType,
)
from moveeasy.domain.exceptions import InvalidInventoryError
from moveeasy.domain.packing import MaterialLine
from moveeasy.domain.services import PackingCalculator

from .conftest import (
    D,
    build_rules,
    custom_item,
    inv,
    room,
    rule,
    rules_with_base,
    with_material,
)

K = ContentKind
S = BoxSize
M = Material
W = PackingWarning
NORMAL = ContentLevel.NORMAL

# Capacidad útil de una caja: volumen × fill_factor (0,85)
CAP = {
    S.PEQUENA: D("0.036") * D("0.85"),
    S.MEDIANA: D("0.061") * D("0.85"),
    S.GRANDE: D("0.096") * D("0.85"),
}


def calc(rooms, level=NORMAL, rules=None, catalog_version="1.0.0"):
    return PackingCalculator().calculate(rooms, level, rules or build_rules(), catalog_version)


def boxes(a=0, b=0, c=0):
    return {S.PEQUENA: a, S.MEDIANA: b, S.GRANDE: c}


def lines(plan):
    return [(m.material, m.quantity, m.unit) for m in plan.materials]


def exact_boxes_rules(volume, kind=K.VARIOS, **overrides):
    """Reglas con un único contenido base en `salon`: el grupo tiene exactamente `volume`."""
    return rules_with_base({RoomType.SALON: (rule(kind, volume),)}, **overrides)


# --- CA-01 / CA-02 / CA-03: redondeo hacia arriba ----------------------------------------------


@pytest.mark.parametrize("n", [1, 2, 3, 7, 20])
def test_ca01_volume_equal_to_capacity_of_n_boxes_gives_n(n):
    plan = calc([room()], rules=exact_boxes_rules(CAP[S.MEDIANA] * n))
    assert plan.rooms[0].boxes == boxes(b=n)


@pytest.mark.parametrize("n", [1, 2, 3, 7, 20])
def test_ca02_volume_slightly_above_capacity_gives_n_plus_one(n):
    plan = calc([room()], rules=exact_boxes_rules(CAP[S.MEDIANA] * n + D("0.000001")))
    assert plan.rooms[0].boxes == boxes(b=n + 1)


def test_ca02_volume_slightly_below_capacity_gives_n():
    plan = calc([room()], rules=exact_boxes_rules(CAP[S.MEDIANA] * 3 - D("0.000001")))
    assert plan.rooms[0].boxes == boxes(b=3)


def test_ca02_tiny_positive_volume_needs_one_box():
    plan = calc([room()], rules=exact_boxes_rules("0.0000001"))
    assert plan.rooms[0].boxes == boxes(b=1)


def test_ca01_ceiling_is_exact_not_affected_by_decimal_precision():
    # 28 dígitos de precisión no deben mover un cociente que cae justo en un entero
    vol = CAP[S.GRANDE] * 1_000_000
    plan = calc([room()], rules=exact_boxes_rules(vol, K.ROPA))
    assert plan.rooms[0].boxes == boxes(c=1_000_000)


def test_ca03_zero_volume_gives_zero_boxes():
    plan = calc([room()], rules=exact_boxes_rules("0"))
    assert plan.rooms[0].boxes == boxes()
    assert plan.boxes_to_buy == boxes()


# --- CA-04: agrupación por (tamaño, fragilidad) ------------------------------------------------


def test_ca04_menaje_and_electronica_share_a_fragile_medium_group():
    rules = rules_with_base({RoomType.SALON: (rule(K.MENAJE, "0.02"), rule(K.ELECTRONICA, "0.02"))})
    packing = calc([room()], rules=rules).rooms[0]
    # agrupados: 0,04 / 0,05185 -> 1 caja (por separado serían 2)
    assert packing.boxes == boxes(b=1)
    assert packing.fragile_boxes == 1


def test_rn04_fragile_and_non_fragile_of_same_size_are_separate_groups():
    rules = rules_with_base({RoomType.SALON: (rule(K.MENAJE, "0.02"), rule(K.VARIOS, "0.02"))})
    packing = calc([room()], rules=rules).rooms[0]
    assert packing.boxes == boxes(b=2)  # 1 frágil + 1 no frágil
    assert packing.fragile_boxes == 1


def test_rn04_same_size_non_fragile_kinds_are_pooled():
    rules = rules_with_base({RoomType.SALON: (rule(K.ROPA, "0.04"), rule(K.TEXTIL, "0.04"))})
    # 0,08 / 0,0816 -> 1 caja grande (por separado serían 2)
    assert calc([room()], rules=rules).rooms[0].boxes == boxes(c=1)


def test_rn06_fragile_boxes_also_count_in_their_size_total():
    plan = calc([room(RoomType.COCINA)])
    assert plan.rooms[0].boxes[S.MEDIANA] == 10
    assert plan.rooms[0].fragile_boxes == 8


# --- CA-05 / RN-02: nivel de contenido ---------------------------------------------------------


def example_a():
    return room(
        RoomType.DORMITORIO,
        inv("armario_2_puertas", 1),
        inv("mesita_noche", 2),
        inv("cama_doble", 1),
        label="Dormitorio",
    )


def example_b():
    return room(
        RoomType.COCINA,
        inv("frigorifico"),
        inv("lavavajillas"),
        inv("microondas"),
        label="Cocina",
    )


def test_ca05_minimalista_gives_3_large_boxes_and_same_furniture():
    normal = calc([example_a()], ContentLevel.NORMAL)
    minimal = calc([example_a()], ContentLevel.MINIMALISTA)
    assert minimal.rooms[0].boxes[S.GRANDE] == 3  # 0,24 / 0,0816 = 2,94
    assert minimal.furniture_volume == normal.furniture_volume
    assert minimal.furniture_volume.value == D("3.80")
    assert minimal.content_level is ContentLevel.MINIMALISTA


def test_rn02_abundante_scales_content_by_its_multiplier():
    plan = calc([example_a()], ContentLevel.ABUNDANTE)
    assert plan.rooms[0].content_volume.value == D("0.69")  # 0,46 × 1,5
    assert plan.furniture_volume.value == D("3.80")


def test_cl14_minimalista_never_gives_more_boxes_than_normal():
    rooms = [example_a(), example_b()]
    normal = sum(calc(rooms, ContentLevel.NORMAL).boxes_to_buy.values())
    minimal = sum(calc(rooms, ContentLevel.MINIMALISTA).boxes_to_buy.values())
    assert minimal < normal


# --- CA-06 / RN-01 / RN-03: contenido por objetos y habitación ---------------------------------


def test_ca06_items_without_profile_add_no_loose_content():
    r = room(RoomType.DORMITORIO, inv("cama_doble"), inv("silla", 4), inv("frigorifico"))
    packing = calc([r]).rooms[0]
    assert packing.content_volume.value == D("0.10")  # solo el textil base del dormitorio
    assert packing.boxes == boxes(c=2)


def test_ca06_otro_adds_no_content():
    otro = custom_item("otro", "0.40", ItemCategory.OTRO, estimated=True)
    r = room(RoomType.DORMITORIO, otro)
    assert calc([r]).rooms[0].content_volume.value == D("0.10")


def test_rn01_profile_content_is_multiplied_by_quantity_and_added_to_base():
    r = room(RoomType.DORMITORIO, inv("mesita_noche", 4))
    assert calc([r]).rooms[0].content_volume.value == D("0.22")  # 0,03×4 + 0,10


def test_rn01_item_with_two_content_rules_adds_both():
    rules = rules_with_base(
        item_contents={"mueble_tv": (rule(K.VARIOS, "0.08"), rule(K.ELECTRONICA, "0.04"))}
    )
    r = room(RoomType.SALON, custom_item("mueble_tv", "0.60"))
    packing = calc([r], rules=rules).rooms[0]
    assert packing.content_volume.value == D("0.12")
    assert packing.boxes == boxes(b=3)  # no frágil 0,08 -> 2 ; frágil 0,04 -> 1


def test_cl01_room_without_items_gets_boxes_from_base_content_only():
    packing = calc([room(RoomType.TRASTERO, label="Trastero")]).rooms[0]
    assert packing.content_volume.value == D("0.30")
    assert packing.boxes == boxes(b=6)  # 0,30 / 0,05185 = 5,79
    assert packing.furniture_volume.value == 0


# --- CA-07 / RN-07 / RN-08: margen solo sobre el total -----------------------------------------


@pytest.mark.parametrize(
    ("per_room", "to_buy"),
    [(0, 0), (1, 2), (2, 3), (5, 6), (9, 10), (10, 11), (20, 22), (21, 24)],
)
def test_ca07_margin_applies_to_the_total_per_size(per_room, to_buy):
    plan = calc([room()], rules=exact_boxes_rules(CAP[S.GRANDE] * per_room, K.ROPA))
    assert plan.rooms[0].boxes == boxes(c=per_room)  # RN-07: sin margen
    assert plan.boxes_to_buy == boxes(c=to_buy)


def test_rn08_margin_is_applied_once_to_the_sum_not_per_room():
    rules = exact_boxes_rules(CAP[S.MEDIANA])
    # dos salones con 1 caja cada uno: suma 2 -> ⌈2,2⌉ = 3 (por habitación serían 2+2)
    plan = calc([room(label="A"), room(label="B")], rules=rules)
    assert [r.boxes[S.MEDIANA] for r in plan.rooms] == [1, 1]
    assert plan.boxes_to_buy[S.MEDIANA] == 3


def test_rn08_margin_zero_gives_the_sum():
    rules = exact_boxes_rules(CAP[S.MEDIANA] * 4, safety_margin=D("0"))
    assert calc([room()], rules=rules).boxes_to_buy == boxes(b=4)


def test_rn08_decimal_product_is_exact_no_float_artefacts():
    # 10 × 1,10 = 11 exacto (con float sería 11,000000000000002 y saldrían 12)
    rules = exact_boxes_rules(CAP[S.MEDIANA] * 10)
    assert calc([room()], rules=rules).boxes_to_buy == boxes(b=11)


# --- Volúmenes (RN-09..RN-12) ------------------------------------------------------------------


def test_rn09_rn10_rn11_volumes_use_full_precision():
    plan = calc([example_a()])
    assert plan.furniture_volume.value == D("3.80")
    assert plan.boxed_volume.value == D("0.602")  # 5×0,096 + 2×0,061, sin margen
    assert plan.total_volume.value == D("4.402")
    assert plan.total_volume.rounded() == D("4.40")  # RN-12: solo se redondea al presentar


def test_rn10_boxed_volume_ignores_the_purchase_margin():
    plan = calc([example_a()])
    bought = sum(
        plan.boxes_to_buy[s] * D(str(v)) for s, v in [(S.MEDIANA, "0.061"), (S.GRANDE, "0.096")]
    )
    assert plan.boxed_volume.value < bought


def test_rn12_round_half_up_on_presentation():
    rules = exact_boxes_rules(CAP[S.PEQUENA] * 1, K.LIBROS, safety_margin=D("0"))
    plan = calc([room(RoomType.SALON, custom_item(volume="0.005"))], rules=rules)
    assert plan.furniture_volume.value == D("0.005")
    assert plan.furniture_volume.rounded() == D("0.01")


def test_rn09_furniture_volume_sums_all_rooms_and_quantities():
    plan = calc(
        [
            room(RoomType.SALON, inv("silla", 4), label="A"),
            room(RoomType.OTRO, inv("cama_doble"), label="B"),
        ]
    )
    assert plan.furniture_volume.value == D("2.80")
    assert [r.furniture_volume.value for r in plan.rooms] == [D("0.80"), D("2.00")]


# --- CA-10: ejemplo A de §5.6 ------------------------------------------------------------------


def test_ca10_example_a_dormitorio():
    plan = calc([example_a()])
    packing = plan.rooms[0]
    assert (packing.label, packing.room_type) == ("Dormitorio", RoomType.DORMITORIO)
    assert packing.boxes == boxes(a=0, b=2, c=5)
    assert packing.fragile_boxes == 0
    assert packing.content_volume.value == D("0.46")
    assert packing.furniture_volume.value == D("3.80")
    assert plan.boxes_to_buy == boxes(a=0, b=3, c=6)
    assert plan.fragile_boxes == 0
    assert plan.furniture_volume.rounded() == D("3.80")
    assert plan.boxed_volume.rounded() == D("0.60")
    assert plan.total_volume.rounded() == D("4.40")
    assert lines(plan) == [
        (M.CINTA_ADHESIVA, 1, MaterialUnit.ROLLO),
        (M.ROTULADOR, 1, MaterialUnit.UNIDAD),
        (M.ETIQUETA, 9, MaterialUnit.UNIDAD),
        (M.FILM_ESTIRABLE, 1, MaterialUnit.ROLLO),
        (M.MANTA_PROTECCION, 2, MaterialUnit.UNIDAD),
    ]
    assert plan.warnings == frozenset()


# --- CA-11: ejemplo B de §5.6 ------------------------------------------------------------------


def test_ca11_example_b_cocina():
    plan = calc([example_b()])
    packing = plan.rooms[0]
    assert packing.boxes == boxes(a=0, b=10, c=0)  # 8 frágiles + 2 no frágiles
    assert packing.fragile_boxes == 8
    assert packing.content_volume.value == D("0.50")
    assert packing.furniture_volume.value == D("1.46")
    assert plan.boxes_to_buy == boxes(b=11)
    assert plan.fragile_boxes == 8
    assert plan.furniture_volume.rounded() == D("1.46")
    assert plan.boxed_volume.rounded() == D("0.61")
    assert plan.total_volume.rounded() == D("2.07")
    assert lines(plan) == [
        (M.CINTA_ADHESIVA, 1, MaterialUnit.ROLLO),
        (M.ROTULADOR, 1, MaterialUnit.UNIDAD),
        (M.ETIQUETA, 11, MaterialUnit.UNIDAD),
        (M.PLASTICO_BURBUJA, 3, MaterialUnit.ROLLO),  # ⌈(8 + 1) / 3⌉
        (M.PAPEL_EMBALAR, 8, MaterialUnit.KG),
        (M.MANTA_PROTECCION, 1, MaterialUnit.UNIDAD),  # solo el frigorífico
        (M.CANTONERA, 4, MaterialUnit.UNIDAD),  # microondas
    ]
    assert plan.warnings == frozenset()


def test_ca10_ca11_multi_room_plan_aggregates_both_examples():
    plan = calc([example_a(), example_b()])
    assert [r.label for r in plan.rooms] == ["Dormitorio", "Cocina"]
    assert plan.boxes_to_buy == boxes(a=0, b=14, c=6)  # medianas ⌈(2 + 10) × 1,1⌉ = ⌈13,2⌉
    assert plan.fragile_boxes == 8
    assert plan.furniture_volume.value == D("5.26")  # 3,80 + 1,46


# --- CA-08: líneas de materiales ---------------------------------------------------------------


def test_ca08_zero_quantity_lines_are_omitted_and_order_follows_the_enum():
    plan = calc([example_b()])
    materials = [m.material for m in plan.materials]
    assert M.FILM_ESTIRABLE not in materials  # sin muebles
    assert materials == sorted(materials, key=list(Material).index)
    assert all(isinstance(m, MaterialLine) and m.quantity > 0 for m in plan.materials)


def test_ca08_empty_materials_when_nothing_to_buy():
    plan = calc([room()], rules=rules_with_base())
    assert plan.materials == ()


# --- CA-09: cada regla de material, con casos en el borde del redondeo -------------------------


def lone_boxes(count, kind=K.VARIOS, size=S.MEDIANA, **overrides):
    """`count` cajas exactas en una habitación y margen 0: cajas a comprar == count."""
    volume = CAP[size] * count
    return rules_with_base(
        {RoomType.SALON: (rule(kind, volume),)}, safety_margin=D("0"), **overrides
    )


def qty(plan, material):
    return next((m.quantity for m in plan.materials if m.material is material), 0)


@pytest.mark.parametrize(
    ("n_boxes", "expected"),
    [(1, 1), (14, 1), (15, 1), (16, 2), (29, 2), (30, 2), (31, 3), (45, 3), (46, 4)],
)
def test_ca09_rn13_cinta_adhesiva_one_roll_per_15_boxes_to_buy(n_boxes, expected):
    plan = calc([room()], rules=lone_boxes(n_boxes))
    assert qty(plan, M.CINTA_ADHESIVA) == expected
    assert (
        next(m.unit for m in plan.materials if m.material is M.CINTA_ADHESIVA) is MaterialUnit.ROLLO
    )


@pytest.mark.parametrize(
    ("n_boxes", "expected"), [(1, 1), (39, 1), (40, 1), (41, 2), (80, 2), (81, 3)]
)
def test_ca09_rn14_rotulador_one_per_40_boxes_to_buy(n_boxes, expected):
    plan = calc([room()], rules=lone_boxes(n_boxes))
    assert qty(plan, M.ROTULADOR) == expected


@pytest.mark.parametrize("n_boxes", [1, 2, 7, 16, 41])
def test_ca09_rn15_etiqueta_one_per_box_to_buy(n_boxes):
    plan = calc([room()], rules=lone_boxes(n_boxes))
    assert qty(plan, M.ETIQUETA) == n_boxes


def test_ca09_rn15_etiqueta_uses_boxes_to_buy_with_margin():
    plan = calc([room()], rules=exact_boxes_rules(CAP[S.MEDIANA] * 10))
    assert qty(plan, M.ETIQUETA) == 11


@pytest.mark.parametrize(
    ("fragile_boxes", "fragile_units", "expected"),
    [(2, 1, 1), (3, 1, 2), (0, 3, 1), (0, 4, 2), (4, 2, 2), (5, 2, 3), (1, 0, 1), (0, 1, 1)],
)
def test_ca09_rn16_plastico_burbuja_one_roll_per_3_fragile_boxes_plus_fragile_units(
    fragile_boxes, fragile_units, expected
):
    rules = lone_boxes(fragile_boxes, K.MENAJE) if fragile_boxes else rules_with_base()
    items = (
        [custom_item("televisor", "0.2", ItemCategory.ELECTRODOMESTICO, True, fragile_units)]
        if fragile_units
        else []
    )
    assert qty(calc([room(RoomType.SALON, *items)], rules=rules), M.PLASTICO_BURBUJA) == expected


@pytest.mark.parametrize("fragile_boxes", [1, 2, 8, 20])
def test_ca09_rn17_papel_embalar_one_kg_per_fragile_box(fragile_boxes):
    plan = calc([room()], rules=lone_boxes(fragile_boxes, K.ELECTRONICA))
    assert qty(plan, M.PAPEL_EMBALAR) == fragile_boxes
    assert next(m.unit for m in plan.materials if m.material is M.PAPEL_EMBALAR) is MaterialUnit.KG


def test_ca09_rn17_papel_embalar_uses_fragile_boxes_without_margin():
    rules = exact_boxes_rules(CAP[S.MEDIANA] * 10, K.MENAJE)  # con margen se comprarían 11
    assert qty(calc([room()], rules=rules), M.PAPEL_EMBALAR) == 10


@pytest.mark.parametrize(
    ("furniture_units", "expected"),
    [(1, 1), (4, 1), (5, 1), (6, 2), (10, 2), (11, 3), (50, 10)],
)
def test_ca09_rn18_film_estirable_one_roll_per_5_furniture_units(furniture_units, expected):
    items = [custom_item("silla", "0.2", ItemCategory.MUEBLE, quantity=furniture_units)]
    plan = calc([room(RoomType.SALON, *items)], rules=rules_with_base())
    assert qty(plan, M.FILM_ESTIRABLE) == expected


def test_ca09_rn18_film_estirable_counts_only_category_mueble_across_rooms():
    items_a = [custom_item("silla", quantity=3)]
    items_b = [
        custom_item("silla", quantity=3),
        custom_item("nevera", category=ItemCategory.ELECTRODOMESTICO, quantity=9),
        custom_item("bici", category=ItemCategory.VOLUMINOSO, quantity=9),
    ]
    plan = calc(
        [room(RoomType.SALON, *items_a, label="A"), room(RoomType.OTRO, *items_b, label="B")],
        rules=rules_with_base(),
    )
    assert qty(plan, M.FILM_ESTIRABLE) == 2  # (3 + 3) / 5


@pytest.mark.parametrize(
    ("volume", "category", "expected"),
    [
        ("0.50", ItemCategory.MUEBLE, 1),  # borde: ≥ 0,50 cuenta
        ("0.49", ItemCategory.MUEBLE, 0),
        ("0.51", ItemCategory.MUEBLE, 1),
        ("0.50", ItemCategory.ELECTRODOMESTICO, 1),
        ("0.49", ItemCategory.ELECTRODOMESTICO, 0),
        ("2.00", ItemCategory.VOLUMINOSO, 0),  # solo mueble o electrodoméstico
        ("2.00", ItemCategory.OTRO, 0),
    ],
)
def test_ca09_rn19_manta_proteccion_threshold_and_categories(volume, category, expected):
    plan = calc(
        [room(RoomType.SALON, custom_item(volume=volume, category=category))],
        rules=rules_with_base(),
    )
    assert qty(plan, M.MANTA_PROTECCION) == expected


def test_ca09_rn19_manta_one_per_unit_not_per_line():
    plan = calc(
        [room(RoomType.SALON, custom_item(volume="1.0", quantity=3))], rules=rules_with_base()
    )
    assert qty(plan, M.MANTA_PROTECCION) == 3


@pytest.mark.parametrize("units", [1, 2, 5])
def test_ca09_rn20_cantonera_four_per_fragile_unit(units):
    items = [custom_item("espejo", "0.1", ItemCategory.VOLUMINOSO, True, units)]
    plan = calc([room(RoomType.SALON, *items)], rules=rules_with_base())
    assert qty(plan, M.CANTONERA) == 4 * units


def test_ca09_rn20_non_fragile_objects_get_no_cantoneras():
    plan = calc([room(RoomType.SALON, custom_item(quantity=5))], rules=rules_with_base())
    assert qty(plan, M.CANTONERA) == 0


@pytest.mark.parametrize(
    ("material_field", "material", "boxes_or_units", "expected"),
    [
        # coeficientes fraccionarios: el redondeo SIEMPRE es hacia arriba
        ("etiquetas_per_box", M.ETIQUETA, 3, 2),  # 3 × 0,5 = 1,5 -> 2
        ("etiquetas_per_box", M.ETIQUETA, 4, 2),  # 2,0 exacto -> 2
        ("papel_kg_per_fragile_box", M.PAPEL_EMBALAR, 3, 2),
        ("papel_kg_per_fragile_box", M.PAPEL_EMBALAR, 4, 2),
    ],
)
def test_ca09_fractional_coefficients_round_up(material_field, material, boxes_or_units, expected):
    kind = K.MENAJE if material is M.PAPEL_EMBALAR else K.VARIOS
    rules = lone_boxes(
        boxes_or_units, kind, material_rules=with_material(**{material_field: D("0.5")})
    )
    assert qty(calc([room()], rules=rules), material) == expected


@pytest.mark.parametrize(("units", "expected"), [(1, 1), (2, 1), (3, 2)])
def test_ca09_rn20_and_rn19_fractional_coefficients_round_up(units, expected):
    item = custom_item("espejo", "0.6", ItemCategory.MUEBLE, True, units)
    rules = rules_with_base(
        material_rules=with_material(cantoneras_per_fragile_item=D("0.5"), mantas_per_item=D("0.5"))
    )
    plan = calc([room(RoomType.SALON, item)], rules=rules)
    assert qty(plan, M.CANTONERA) == expected
    assert qty(plan, M.MANTA_PROTECCION) == expected


# --- CA-12: warnings ---------------------------------------------------------------------------


def test_ca12_empty_plan_and_room_without_boxes_when_nothing_to_pack():
    plan = calc([room(RoomType.SALON)], rules=rules_with_base())
    assert plan.warnings == frozenset({W.EMPTY_PLAN, W.ROOM_WITHOUT_BOXES})
    assert plan.boxes_to_buy == boxes() and plan.furniture_volume.value == 0


def test_ca12_no_empty_plan_when_there_is_furniture_but_room_without_boxes():
    plan = calc([room(RoomType.SALON, inv("silla"))], rules=rules_with_base())
    assert plan.warnings == frozenset({W.ROOM_WITHOUT_BOXES})


def test_ca12_no_empty_plan_when_there_are_boxes_but_no_furniture():
    plan = calc([room(RoomType.TRASTERO)])
    assert plan.warnings == frozenset()


def test_ca12_room_without_boxes_when_only_one_of_several_rooms_is_empty():
    rules = rules_with_base({RoomType.SALON: (rule(K.VARIOS, "0.1"),)})
    plan = calc(
        [room(RoomType.SALON, label="A"), room(RoomType.DORMITORIO, label="B")], rules=rules
    )
    assert plan.warnings == frozenset({W.ROOM_WITHOUT_BOXES})


def test_ca12_estimated_items_included():
    otro = custom_item("otro", "0.40", ItemCategory.OTRO, estimated=True)
    plan = calc([room(RoomType.DORMITORIO, otro)])
    assert plan.warnings == frozenset({W.ESTIMATED_ITEMS_INCLUDED})


def test_ca12_estimated_warning_absent_for_catalog_items(packing_rules):
    assert W.ESTIMATED_ITEMS_INCLUDED not in calc([example_a()]).warnings


def test_ca12_all_three_warnings_can_coexist():
    otro = custom_item("otro", "0.40", ItemCategory.OTRO, estimated=True)
    rules = rules_with_base()
    plan = calc([room(RoomType.SALON, otro)], rules=rules)
    assert plan.warnings == frozenset({W.ESTIMATED_ITEMS_INCLUDED, W.ROOM_WITHOUT_BOXES})
    # otro con volumen estimado cuenta como mobiliario: no es plan vacío
    assert W.EMPTY_PLAN not in plan.warnings


# --- RN-24 y estructura del plan ---------------------------------------------------------------


def test_rn24_plan_includes_rules_and_catalog_versions():
    plan = calc([example_a()], rules=build_rules(version="2.3.4"), catalog_version="9.8.7")
    assert (plan.rules_version, plan.catalog_version) == ("2.3.4", "9.8.7")


def test_boxes_maps_always_contain_the_three_sizes():
    plan = calc([room(RoomType.SALON)], rules=rules_with_base())
    assert set(plan.boxes_to_buy) == set(BoxSize) == set(plan.rooms[0].boxes)


def test_rooms_keep_input_order_and_labels():
    labels = ["Zeta", "Alfa", "Mitad"]
    plan = calc([room(label=label) for label in labels])
    assert [r.label for r in plan.rooms] == labels


def test_calculation_is_deterministic():
    rooms = [example_a(), example_b()]
    assert calc(rooms) == calc(rooms)


def test_plan_is_immutable():
    plan = calc([example_a()])
    with pytest.raises(FrozenInstanceError):
        plan.total_volume = None
    with pytest.raises(TypeError):
        plan.boxes_to_buy[S.GRANDE] = 0
    with pytest.raises(TypeError):
        plan.rooms[0].boxes[S.GRANDE] = 0
    assert isinstance(plan.rooms, tuple) and isinstance(plan.materials, tuple)
    assert isinstance(plan.warnings, frozenset)


def test_calculator_does_not_mutate_its_inputs():
    rooms = [example_a()]
    rules = build_rules()
    before = (rooms[0], rules)
    calc(rooms, rules=rules)
    assert (rooms[0], rules) == before


# --- Límites de habitaciones (R-03) ------------------------------------------------------------


@pytest.mark.parametrize("count", [0, 31, 100])
def test_r03_room_count_outside_1_30_is_rejected(count):
    rooms = [room(label=f"H{i}") for i in range(count)]
    with pytest.raises(InvalidInventoryError):
        calc(rooms)


@pytest.mark.parametrize("count", [1, 30])
def test_r03_room_count_1_and_30_are_accepted(count):
    rooms = [room(label=f"H{i}") for i in range(count)]
    assert len(calc(rooms).rooms) == count


def test_calculator_does_not_check_duplicate_labels_that_is_application_level():
    assert len(calc([room(label="A"), room(label="A")]).rooms) == 2
