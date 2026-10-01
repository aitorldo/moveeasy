"""EstimatePacking (spec 02 §6.2): CA-15..CA-19."""

from decimal import Decimal

import pytest

from moveeasy.application.dto import (
    EstimatePackingCommand,
    ItemInput,
    PackingPlanResult,
    RoomInput,
)
from moveeasy.application.errors import (
    ApplicationError,
    DuplicateRoomLabelError,
    InvalidEstimatedVolumeError,
    UnknownCatalogKeyError,
)
from moveeasy.application.estimate_packing import EstimatePacking
from moveeasy.domain.enums import BoxSize, ContentLevel, ItemCategory, PackingWarning, RoomType
from moveeasy.domain.exceptions import InvalidInventoryError
from moveeasy.domain.services import PackingCalculator
from tests.unit.application.fakes import (
    FakeCatalogRepository,
    FakePackingRulesRepository,
    SpyPackingCalculator,
)
from tests.unit.domain.conftest import build_rules, inv, room

D = Decimal
NORMAL = ContentLevel.NORMAL


def it(key, quantity=1, estimated=None):
    return ItemInput(key, quantity, None if estimated is None else D(str(estimated)))


def room_in(label, room_type, *items):
    return RoomInput(label, room_type, tuple(items))


def command(*rooms, level=NORMAL):
    return EstimatePackingCommand(level, tuple(rooms))


@pytest.fixture
def spy():
    return SpyPackingCalculator()


@pytest.fixture
def use_case(packing_catalog, packing_rules, spy):
    return EstimatePacking(
        FakePackingRulesRepository(packing_rules), FakeCatalogRepository(packing_catalog), spy
    )


def items_sent_to_calculator(spy, room_index=0):
    return spy.calls[0][0][room_index].items


# --- Flujo y ejemplos de referencia ------------------------------------------------------------


def example_a():
    return room_in(
        "Dormitorio",
        RoomType.DORMITORIO,
        it("armario_2_puertas"),
        it("mesita_noche", 2),
        it("cama_doble"),
    )


def example_b():
    return room_in(
        "Cocina", RoomType.COCINA, it("frigorifico"), it("lavavajillas"), it("microondas")
    )


def test_flow_result_matches_the_domain_calculator_for_example_a(use_case, packing_rules):
    result = use_case.execute(command(example_a()))

    direct = PackingCalculator().calculate(
        [
            room(
                RoomType.DORMITORIO,
                inv("armario_2_puertas"),
                inv("mesita_noche", 2),
                inv("cama_doble"),
                label="Dormitorio",
            )
        ],
        NORMAL,
        packing_rules,
        "1.0.0",
    )
    assert isinstance(result, PackingPlanResult)
    assert result == PackingPlanResult.from_plan(direct)
    assert result.rooms[0].boxes == {BoxSize.PEQUENA: 0, BoxSize.MEDIANA: 2, BoxSize.GRANDE: 5}
    assert result.boxes_to_buy == {BoxSize.PEQUENA: 0, BoxSize.MEDIANA: 3, BoxSize.GRANDE: 6}
    assert result.total_volume == D("4.40")


def test_flow_example_b_through_the_use_case(use_case):
    result = use_case.execute(command(example_b()))
    assert result.rooms[0].fragile_boxes == 8
    assert result.boxes_to_buy[BoxSize.MEDIANA] == 11
    assert result.total_volume == D("2.07")


def test_flow_passes_level_versions_and_rules_to_the_calculator(
    use_case, spy, packing_rules, packing_catalog
):
    result = use_case.execute(command(example_a(), level=ContentLevel.MINIMALISTA))

    _, level, rules, catalog_version = spy.calls[0]
    assert level is ContentLevel.MINIMALISTA and result.content_level is level
    assert rules is packing_rules
    assert catalog_version == packing_catalog.version == result.catalog_version
    assert result.rules_version == packing_rules.version


def test_flow_repositories_are_queried_once_each(packing_catalog, packing_rules, spy):
    catalog_repo = FakeCatalogRepository(packing_catalog)
    rules_repo = FakePackingRulesRepository(packing_rules)
    EstimatePacking(rules_repo, catalog_repo, spy).execute(command(example_a(), example_b()))
    assert (catalog_repo.calls, rules_repo.calls) == (1, 1)


def test_flow_rooms_keep_order_and_stripped_labels(use_case):
    result = use_case.execute(
        command(
            room_in("  Zeta ", RoomType.SALON),
            room_in("Alfa", RoomType.COCINA),
            room_in("Mitad", RoomType.BANO),
        )
    )
    assert [r.label for r in result.rooms] == ["Zeta", "Alfa", "Mitad"]


def test_flow_default_calculator_is_the_domain_one(packing_catalog, packing_rules):
    result = EstimatePacking(
        FakePackingRulesRepository(packing_rules), FakeCatalogRepository(packing_catalog)
    ).execute(command(example_a()))
    assert result.total_volume == D("4.40")


def test_flow_empty_items_room_uses_base_content_only(use_case):
    result = use_case.execute(command(room_in("Trastero", RoomType.TRASTERO)))  # CL-01
    assert result.rooms[0].boxes[BoxSize.MEDIANA] == 6
    assert result.furniture_volume == D("0.00")


# --- CA-15: el volumen sale siempre del catálogo -----------------------------------------------


def test_ca15_catalog_item_ignores_client_volume_cl06(use_case, spy):
    result = use_case.execute(command(room_in("Salón", RoomType.SALON, it("silla", 2, "99"))))

    (item,) = items_sent_to_calculator(spy)
    assert item.unit_volume.value == D("0.20")  # del catálogo, no 99
    assert item.is_estimated is False
    assert (item.name, item.category, item.fragile) == ("Silla", ItemCategory.MUEBLE, False)
    assert result.furniture_volume == D("0.40")
    assert PackingWarning.ESTIMATED_ITEMS_INCLUDED not in result.warnings


@pytest.mark.parametrize("client_volume", ["0", "-5", "NaN", "Infinity", "99", "0.0001"])
def test_ca15_any_client_volume_is_ignored_for_catalog_items(use_case, spy, client_volume):
    # incluso valores inválidos: para objetos de catálogo se ignoran sin validarlos
    use_case.execute(command(room_in("Salón", RoomType.SALON, it("cama_doble", 1, client_volume))))
    assert items_sent_to_calculator(spy)[0].unit_volume.value == D("2.00")


def test_ca15_catalog_attributes_come_from_the_catalog(use_case, spy):
    use_case.execute(command(room_in("Cocina", RoomType.COCINA, it("microondas"))))
    (item,) = items_sent_to_calculator(spy)
    assert (item.catalog_key, item.name, item.fragile) == ("microondas", "Microondas", True)
    assert item.category is ItemCategory.ELECTRODOMESTICO


# --- CA-16: clave inexistente ------------------------------------------------------------------


def test_ca16_unknown_key_raises_and_calculator_is_not_called(use_case, spy):
    with pytest.raises(UnknownCatalogKeyError) as exc_info:
        use_case.execute(command(room_in("Salón", RoomType.SALON, it("jacuzzi"))))
    assert spy.calls == []
    assert exc_info.value.catalog_key == "jacuzzi"
    assert "jacuzzi" not in str(exc_info.value)  # no se devuelve entrada del usuario por accidente


def test_ca16_unknown_key_in_a_later_room_also_aborts(use_case, spy):
    with pytest.raises(UnknownCatalogKeyError):
        use_case.execute(
            command(example_a(), room_in("Cocina", RoomType.COCINA, it("nave_espacial")))
        )
    assert spy.calls == []


def test_ca16_unknown_key_is_not_reclassified_as_otro(use_case):
    with pytest.raises(UnknownCatalogKeyError):
        use_case.execute(command(room_in("Salón", RoomType.SALON, it("jacuzzi", 1, "1.5"))))


def test_ca16_keys_are_case_sensitive(use_case):
    with pytest.raises(UnknownCatalogKeyError):
        use_case.execute(command(room_in("Salón", RoomType.SALON, it("Silla"))))


# --- CA-17: `otro` y su volumen estimado -------------------------------------------------------


@pytest.mark.parametrize(
    "estimated", [None, "0", "0.009", "3.01", "5.00", "-1", "NaN", "Infinity", "-Infinity"]
)
def test_ca17_otro_with_missing_or_out_of_range_volume_is_rejected(use_case, spy, estimated):
    cmd = command(room_in("Salón", RoomType.SALON, it("otro", 1, estimated)))  # CL-05
    with pytest.raises(InvalidEstimatedVolumeError):
        use_case.execute(cmd)
    assert spy.calls == []


@pytest.mark.parametrize("estimated", ["0.01", "0.40", "1.5", "3.00", "3"])
def test_ca17_otro_with_valid_volume_is_accepted_as_estimated(use_case, spy, estimated):
    result = use_case.execute(command(room_in("Salón", RoomType.SALON, it("otro", 2, estimated))))

    (item,) = items_sent_to_calculator(spy)
    assert item.is_estimated is True
    assert item.unit_volume.value == D(estimated)
    assert (item.name, item.category, item.fragile) == ("Otro objeto", ItemCategory.OTRO, False)
    assert item.quantity == 2
    assert PackingWarning.ESTIMATED_ITEMS_INCLUDED in result.warnings


def test_ca17_non_decimal_estimate_is_rejected(use_case):
    cmd = command(room_in("Salón", RoomType.SALON, ItemInput("otro", 1, 0.4)))  # type: ignore[arg-type]
    with pytest.raises(InvalidEstimatedVolumeError):
        use_case.execute(cmd)


def test_ca17_estimated_volume_counts_as_furniture(use_case):
    result = use_case.execute(command(room_in("Salón", RoomType.SALON, it("otro", 3, "0.40"))))
    assert result.furniture_volume == D("1.20")


# --- CA-18: fusión de claves repetidas ---------------------------------------------------------


def test_ca18_repeated_keys_are_merged_summing_quantities(use_case, spy):
    use_case.execute(
        command(room_in("Salón", RoomType.SALON, it("silla", 2), it("cama_doble"), it("silla", 3)))
    )
    items = items_sent_to_calculator(spy)
    assert [(i.catalog_key, i.quantity) for i in items] == [("silla", 5), ("cama_doble", 1)]


def test_ca18_merge_keeps_first_appearance_order(use_case, spy):
    use_case.execute(
        command(
            room_in(
                "Salón",
                RoomType.SALON,
                it("silla"),
                it("mesita_noche"),
                it("silla"),
                it("cama_doble"),
            )
        )
    )
    assert [i.catalog_key for i in items_sent_to_calculator(spy)] == [
        "silla",
        "mesita_noche",
        "cama_doble",
    ]


def test_ca18_merging_up_to_exactly_50_is_allowed(use_case, spy):
    use_case.execute(command(room_in("Salón", RoomType.SALON, it("silla", 25), it("silla", 25))))
    assert items_sent_to_calculator(spy)[0].quantity == 50


def test_ca18_merged_quantity_over_50_is_rejected_cl10(use_case, spy):
    cmd = command(room_in("Salón", RoomType.SALON, it("silla", 30), it("silla", 30)))
    with pytest.raises(InvalidInventoryError):
        use_case.execute(cmd)
    assert spy.calls == []


@pytest.mark.parametrize("quantity", [0, -3, 51, 1000])
def test_ca18_each_input_quantity_is_validated_before_merging(use_case, spy, quantity):
    # sin esta comprobación, 0 + 5 o -3 + 5 pasarían como 5 y 2
    cmd = command(room_in("Salón", RoomType.SALON, it("silla", quantity), it("silla", 5)))
    with pytest.raises(InvalidInventoryError):
        use_case.execute(cmd)
    assert spy.calls == []


@pytest.mark.parametrize("quantity", [0, -3, 51, 1000])
def test_ca18_invalid_quantity_in_the_merged_entry_is_also_rejected(use_case, spy, quantity):
    # el valor roto llega DESPUÉS: sin validar cada entrada, 5 + 0 = 5 y 5 + (-3) = 2 pasarían
    cmd = command(room_in("Salón", RoomType.SALON, it("silla", 5), it("silla", quantity)))
    with pytest.raises(InvalidInventoryError):
        use_case.execute(cmd)
    assert spy.calls == []


@pytest.mark.parametrize("quantity", [0, -1, 51, True, 1.5])
def test_ca18_invalid_single_quantity_is_rejected(use_case, quantity):
    cmd = command(room_in("Salón", RoomType.SALON, ItemInput("silla", quantity)))  # type: ignore[arg-type]
    with pytest.raises(InvalidInventoryError):
        use_case.execute(cmd)


def test_ca18_otro_entries_are_never_merged(use_case, spy):
    use_case.execute(
        command(
            room_in(
                "Salón",
                RoomType.SALON,
                it("otro", 1, "0.40"),
                it("otro", 2, "0.40"),
                it("otro", 1, "1"),
            )
        )
    )
    items = items_sent_to_calculator(spy)
    assert [(i.quantity, i.unit_volume.value) for i in items] == [
        (1, D("0.40")),
        (2, D("0.40")),
        (1, D("1")),
    ]


def test_ca18_same_key_in_different_rooms_is_not_merged(use_case, spy):
    use_case.execute(
        command(
            room_in("A", RoomType.SALON, it("silla", 30)),
            room_in("B", RoomType.COMEDOR, it("silla", 30)),
        )
    )
    assert [r.items[0].quantity for r in spy.calls[0][0]] == [30, 30]


def test_ca18_more_than_100_distinct_items_is_rejected_by_the_domain(use_case, spy):
    items = tuple(it("otro", 1, "0.1") for _ in range(101))
    with pytest.raises(InvalidInventoryError):
        use_case.execute(command(RoomInput("Salón", RoomType.SALON, items)))
    assert spy.calls == []


# --- CA-19: etiquetas únicas -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Dormitorio", " dormitorio "),  # CL-07
        ("Dormitorio", "DORMITORIO"),
        ("  Sala  ", "sala"),
        ("Straße", "STRASSE"),  # casefold, no solo lower()
        ("Ñandú", "ñANDÚ"),
    ],
)
def test_ca19_labels_equal_ignoring_case_and_outer_spaces_are_duplicates(
    use_case, spy, first, second
):
    cmd = command(room_in(first, RoomType.DORMITORIO), room_in(second, RoomType.SALON))
    with pytest.raises(DuplicateRoomLabelError):
        use_case.execute(cmd)
    assert spy.calls == []


def test_ca19_duplicate_detected_between_non_adjacent_rooms(use_case):
    with pytest.raises(DuplicateRoomLabelError):
        use_case.execute(
            command(
                room_in("A", RoomType.SALON),
                room_in("B", RoomType.COCINA),
                room_in("a", RoomType.BANO),
            )
        )


@pytest.mark.parametrize(
    ("first", "second"),
    [("Dormitorio 1", "Dormitorio 2"), ("Sala", "Sa la"), ("A", "B")],
)
def test_ca19_different_labels_are_accepted(use_case, first, second):
    result = use_case.execute(
        command(room_in(first, RoomType.SALON), room_in(second, RoomType.SALON))
    )
    assert len(result.rooms) == 2


def test_ca19_duplicate_error_does_not_leak_the_label(use_case):
    with pytest.raises(DuplicateRoomLabelError) as exc_info:
        use_case.execute(
            command(room_in("Secreto", RoomType.SALON), room_in("secreto", RoomType.SALON))
        )
    assert "ecreto" not in str(exc_info.value)


def test_ca19_invalid_label_is_a_domain_error_not_a_duplicate_error(use_case):
    with pytest.raises(InvalidInventoryError):
        use_case.execute(command(room_in("  ", RoomType.SALON)))  # CL-08


# --- Límites de habitaciones (R-03) y errores --------------------------------------------------


@pytest.mark.parametrize("count", [0, 31])
def test_r03_room_count_outside_1_30_propagates_the_domain_error(use_case, count):
    rooms = [room_in(f"H{i}", RoomType.SALON) for i in range(count)]
    with pytest.raises(InvalidInventoryError):
        use_case.execute(command(*rooms))


def test_r03_thirty_rooms_are_accepted(use_case):
    rooms = [room_in(f"H{i}", RoomType.SALON) for i in range(30)]
    assert len(use_case.execute(command(*rooms)).rooms) == 30


@pytest.mark.parametrize(
    "error_type", [UnknownCatalogKeyError, InvalidEstimatedVolumeError, DuplicateRoomLabelError]
)
def test_application_errors_share_the_application_base(error_type):
    assert issubclass(error_type, ApplicationError)


def test_use_case_is_synchronous():
    import inspect

    assert not inspect.iscoroutinefunction(EstimatePacking.execute)
    assert build_rules() is not None


def test_flow_passes_the_catalog_version_not_the_rules_version(packing_catalog, spy):
    from moveeasy.domain.catalog import Catalog

    catalog = Catalog("1.2.0", [packing_catalog.get(k) for k in packing_catalog.keys])
    rules = build_rules(version="3.4.5")
    result = EstimatePacking(
        FakePackingRulesRepository(rules), FakeCatalogRepository(catalog), spy
    ).execute(command(example_a()))

    assert spy.calls[0][3] == "1.2.0"
    assert (result.catalog_version, result.rules_version) == ("1.2.0", "3.4.5")
