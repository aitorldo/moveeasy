"""JsonPackingRulesRepository y validación cruzada con el catálogo (spec 02 §7, CA-20, CA-21)."""

import copy
import json
from decimal import Decimal

import pytest

from moveeasy.application.dto import EstimatePackingCommand, ItemInput, RoomInput
from moveeasy.application.estimate_packing import EstimatePacking
from moveeasy.domain.catalog import Catalog
from moveeasy.domain.constants import SEMVER_PATTERN
from moveeasy.domain.enums import BoxSize, ContentKind, ContentLevel, RoomType
from moveeasy.domain.packing import PackingRules
from moveeasy.infrastructure.catalog import DEFAULT_CATALOG_PATH, JsonCatalogRepository
from moveeasy.infrastructure.packing_rules import (
    DEFAULT_PACKING_RULES_PATH,
    JsonPackingRulesRepository,
    PackingRulesLoadError,
    RulesCatalogMismatchError,
    ensure_rules_match_catalog,
)
from tests.unit.domain.conftest import build_rules, item

D = Decimal
REAL_TEXT = DEFAULT_PACKING_RULES_PATH.read_text("utf-8")
REAL = json.loads(REAL_TEXT)


def write(tmp_path, content) -> str:
    path = tmp_path / "packing_rules.json"
    path.write_text(content if isinstance(content, str) else json.dumps(content), "utf-8")
    return path


def mutated(mutate):
    data = copy.deepcopy(REAL)
    mutate(data)
    return data


# --- CA-20: el JSON real del repo --------------------------------------------------------------


def test_ca20_repo_rules_load_and_version_is_semver():
    rules = JsonPackingRulesRepository(DEFAULT_PACKING_RULES_PATH).get_rules()
    assert isinstance(rules, PackingRules)
    assert SEMVER_PATTERN.fullmatch(rules.version)
    assert rules.version == "1.0.0"


def test_ca20_default_path_points_next_to_the_catalog():
    assert DEFAULT_PACKING_RULES_PATH.parent == DEFAULT_CATALOG_PATH.parent
    assert DEFAULT_PACKING_RULES_PATH.name == "packing_rules.json"
    assert DEFAULT_PACKING_RULES_PATH.is_file()


def test_ca20_repo_json_matches_every_value_of_7_2_and_5_4():
    # build_rules() transcribe §7.2 y §5.4 a mano en los tests de dominio: igualdad completa
    assert JsonPackingRulesRepository().get_rules() == build_rules()


def test_ca20_repo_json_spot_checks():
    rules = JsonPackingRulesRepository().get_rules()
    assert rules.fill_factor == D("0.85") and rules.safety_margin == D("0.10")
    assert rules.boxes[BoxSize.GRANDE].volume_m3 == D("0.096")
    assert rules.level_multipliers[ContentLevel.MINIMALISTA] == D("0.6")
    assert rules.kind_packing[ContentKind.MENAJE].fragile is True
    assert rules.kind_packing[ContentKind.LIBROS].box_size is BoxSize.PEQUENA
    assert [r.kind for r in rules.item_contents["mueble_tv"]] == [
        ContentKind.VARIOS,
        ContentKind.ELECTRONICA,
    ]
    assert set(rules.room_base_contents) == set(RoomType)
    assert rules.material_rules.manta_min_unit_volume_m3 == D("0.50")


def test_ca20_values_are_exact_decimals_not_floats():
    rules = JsonPackingRulesRepository().get_rules()
    assert rules.boxes[BoxSize.PEQUENA].volume_m3 == D("0.036")  # sin error binario
    assert str(rules.fill_factor) == "0.85"
    assert all(isinstance(spec.volume_m3, Decimal) for spec in rules.boxes.values())


def test_ca20_get_rules_serves_the_in_memory_object():
    repo = JsonPackingRulesRepository(DEFAULT_PACKING_RULES_PATH)
    assert repo.get_rules() is repo.get_rules()


def test_ca20_json_has_the_nine_material_coefficients_of_5_4():
    assert len(REAL["materials"]) == 9


# --- CA-20: JSON inválidos impiden arrancar ----------------------------------------------------

BAD_TEXTS = {
    "no es json": "{no es json",
    "vacío": "",
    "lista en la raíz": "[]",
    "null": "null",
    "NaN literal": REAL_TEXT.replace('"fill_factor": 0.85', '"fill_factor": NaN'),
    "claves duplicadas": REAL_TEXT.replace(
        '"fill_factor": 0.85,', '"fill_factor": 0.85,\n  "fill_factor": 0.9,'
    ),
}


@pytest.mark.parametrize("text", BAD_TEXTS.values(), ids=BAD_TEXTS.keys())
def test_ca20_malformed_json_prevents_startup(tmp_path, text):
    if text == REAL_TEXT:
        pytest.fail("el reemplazo del test no se aplicó")
    with pytest.raises(PackingRulesLoadError):
        JsonPackingRulesRepository(write(tmp_path, text))


def test_ca20_missing_file_prevents_startup(tmp_path):
    with pytest.raises(PackingRulesLoadError):
        JsonPackingRulesRepository(tmp_path / "no_existe.json")


def _set(path, value):
    def mutate(data):
        target = data
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return mutate


def _drop(*path):
    def mutate(data):
        target = data
        for key in path[:-1]:
            target = target[key]
        del target[path[-1]]

    return mutate


BAD_RULES = {
    # campos ausentes
    "falta version": _drop("version"),
    "falta fill_factor": _drop("fill_factor"),
    "falta safety_margin": _drop("safety_margin"),
    "falta boxes": _drop("boxes"),
    "falta material": _drop("materials", "cinta_adhesiva_boxes_per_roll"),
    "falta volume_m3 de caja": _drop("boxes", "mediana", "volume_m3"),
    "falta dimensions_cm": _drop("boxes", "mediana", "dimensions_cm"),
    "falta fragile": _drop("kind_packing", "ropa", "fragile"),
    # rangos
    "fill_factor 0.49": _set(["fill_factor"], 0.49),
    "fill_factor 1.01": _set(["fill_factor"], 1.01),
    "safety_margin 0.51": _set(["safety_margin"], 0.51),
    "safety_margin negativo": _set(["safety_margin"], -0.1),
    "multiplicador 0": _set(["level_multipliers", "normal"], 0),
    "volumen de caja 0": _set(["boxes", "mediana", "volume_m3"], 0),
    "volumen de contenido negativo": _set(["item_contents", "comoda", 0, "volume_m3"], -0.1),
    "coeficiente de material 0": _set(["materials", "rotulador_boxes_per_unit"], 0),
    "coeficiente de material negativo": _set(["materials", "etiqueta_per_box"], -1),
    "dimensions_cm con 2 lados": _set(["boxes", "mediana", "dimensions_cm"], [50, 35]),
    "dimensions_cm con lado 0": _set(["boxes", "mediana", "dimensions_cm"], [50, 0, 35]),
    "versión no semver": _set(["version"], "uno"),
    # estructura incompleta o con elementos de más
    "falta un tamaño de caja": _drop("boxes", "pequena"),
    "falta un nivel": _drop("level_multipliers", "abundante"),
    "falta un tipo de contenido": _drop("kind_packing", "libros"),
    "room_type sin base": _drop("room_base_contents", "terraza"),
    "room_type desconocido": _set(["room_base_contents", "garaje"], []),
    "tamaño de caja desconocido": _set(
        ["boxes", "gigante"], {"volume_m3": 1, "dimensions_cm": [1, 1, 1]}
    ),
    "kind desconocido en item_contents": _set(["item_contents", "comoda", 0, "kind"], "joyas"),
    "kind desconocido en room_base": _set(["room_base_contents", "salon", 0, "kind"], "joyas"),
    "caja desconocida en kind_packing": _set(["kind_packing", "ropa", "box"], "gigante"),
    "clave de item_contents con formato inválido": _set(["item_contents", "Armario Raro"], []),
    # campos extra (mass assignment / typos)
    "campo extra en raíz": _set(["price"], 0),
    "campo extra en caja": _set(["boxes", "mediana", "color"], "rojo"),
    "campo extra en material": _set(["materials", "extra"], 1),
    "campo extra en regla": _set(["item_contents", "comoda", 0, "extra"], 1),
    # tipos
    "fill_factor como cadena": _set(["fill_factor"], "0.85"),
    "fill_factor booleano": _set(["fill_factor"], True),
    "volumen como cadena": _set(["boxes", "mediana", "volume_m3"], "0.061"),
    "fragile como cadena": _set(["kind_packing", "ropa", "fragile"], "no"),
    "fragile como entero": _set(["kind_packing", "ropa", "fragile"], 0),
    "boxes como lista": _set(["boxes"], []),
    "item_contents como lista": _set(["item_contents"], []),
    "version numérica": _set(["version"], 1),
}


@pytest.mark.parametrize("mutate", BAD_RULES.values(), ids=BAD_RULES.keys())
def test_ca20_invalid_rules_prevent_startup(tmp_path, mutate):
    with pytest.raises(PackingRulesLoadError):
        JsonPackingRulesRepository(write(tmp_path, mutated(mutate)))


def test_ca20_valid_rules_in_tmp_path_load(tmp_path):
    rules = JsonPackingRulesRepository(write(tmp_path, REAL)).get_rules()
    assert rules == build_rules()


@pytest.mark.parametrize("coefficient", [0.25, 1, 100])
def test_ca20_tunable_values_are_data_not_code(tmp_path, coefficient):
    data = mutated(_set(["materials", "cinta_adhesiva_boxes_per_roll"], coefficient))
    rules = JsonPackingRulesRepository(write(tmp_path, data)).get_rules()
    assert rules.material_rules.cinta_boxes_per_roll == D(str(coefficient))


def test_ca20_error_message_names_the_failing_field_but_not_its_value(tmp_path):
    secret_looking = 987654.321
    data = mutated(_set(["fill_factor"], secret_looking))
    with pytest.raises(PackingRulesLoadError) as exc_info:
        JsonPackingRulesRepository(write(tmp_path, data))
    message = str(exc_info.value)
    assert "fill_factor" in message
    assert "987654" not in message
    assert "packing_rules.json" in message


def test_ca20_error_message_for_missing_field_names_the_field(tmp_path):
    with pytest.raises(PackingRulesLoadError) as exc_info:
        JsonPackingRulesRepository(write(tmp_path, mutated(_drop("safety_margin"))))
    assert "safety_margin" in str(exc_info.value)


def test_ca20_error_message_for_missing_room_type_names_the_room(tmp_path):
    with pytest.raises(PackingRulesLoadError) as exc_info:
        JsonPackingRulesRepository(write(tmp_path, mutated(_drop("room_base_contents", "terraza"))))
    assert "room_base_contents" in str(exc_info.value)


# --- CA-21: validación cruzada con el catálogo -------------------------------------------------


def catalog_with(*keys):
    return Catalog("1.0.0", [item(k, "1.0") for k in (*keys, "otro")])


def test_ca21_real_rules_match_the_real_catalog():
    catalog = JsonCatalogRepository().get_catalog()
    ensure_rules_match_catalog(JsonPackingRulesRepository().get_rules(), catalog)  # no lanza


def test_ca21_every_item_contents_key_exists_in_the_real_catalog():
    catalog = JsonCatalogRepository().get_catalog()
    assert set(REAL["item_contents"]) <= set(catalog.keys)


def test_ca21_unknown_key_in_item_contents_is_rejected():
    rules = build_rules(item_contents={"jacuzzi": build_rules().item_contents["comoda"]})
    with pytest.raises(RulesCatalogMismatchError) as exc_info:
        ensure_rules_match_catalog(rules, catalog_with("comoda"))
    assert "jacuzzi" in str(exc_info.value)
    assert "item_contents" in str(exc_info.value)


def test_ca21_message_lists_all_unknown_keys_sorted_and_the_catalog_version():
    contents = build_rules().item_contents["comoda"]
    rules = build_rules(item_contents={"zeta_x": contents, "alfa_x": contents, "comoda": contents})
    with pytest.raises(RulesCatalogMismatchError) as exc_info:
        ensure_rules_match_catalog(rules, catalog_with("comoda"))
    message = str(exc_info.value)
    assert message.index("alfa_x") < message.index("zeta_x")
    assert "comoda'" not in message  # la que sí existe no se lista
    assert "1.0.0" in message


def test_ca21_rules_without_item_contents_are_consistent_with_any_catalog():
    ensure_rules_match_catalog(build_rules(item_contents={}), catalog_with())


def test_ca21_mismatch_is_a_packing_rules_load_error():
    assert issubclass(RulesCatalogMismatchError, PackingRulesLoadError)


def test_ca21_catalog_missing_a_rules_key_is_detected_end_to_end(tmp_path):
    catalog = JsonCatalogRepository().get_catalog()
    reduced = Catalog(catalog.version, [catalog.get(k) for k in catalog.keys if k != "estanteria"])
    rules = JsonPackingRulesRepository().get_rules()
    with pytest.raises(RulesCatalogMismatchError) as exc_info:
        ensure_rules_match_catalog(rules, reduced)
    assert "estanteria" in str(exc_info.value)


# --- Regresión: ejemplos A y B de §5.6 con las reglas REALES (CA-10 y CA-11) -------------------


@pytest.fixture(scope="module")
def real_use_case():
    return EstimatePacking(JsonPackingRulesRepository(), JsonCatalogRepository())


def estimate(use_case, label, room_type, *items, level=ContentLevel.NORMAL):
    rooms = (RoomInput(label, room_type, tuple(ItemInput(k, q) for k, q in items)),)
    return use_case.execute(EstimatePackingCommand(level, rooms))


def lines(result):
    return [(m.material.value, m.quantity, m.unit.value) for m in result.materials]


def test_regression_example_a_dormitorio_with_real_rules(real_use_case):
    result = estimate(
        real_use_case,
        "Dormitorio",
        RoomType.DORMITORIO,
        ("armario_2_puertas", 1),
        ("mesita_noche", 2),
        ("cama_doble", 1),
    )
    assert dict(result.rooms[0].boxes) == {"pequena": 0, "mediana": 2, "grande": 5}
    assert dict(result.boxes_to_buy) == {"pequena": 0, "mediana": 3, "grande": 6}
    assert result.rooms[0].fragile_boxes == 0 and result.fragile_boxes == 0
    assert result.rooms[0].content_volume.rounded() == D("0.46")
    assert result.furniture_volume == D("3.80")
    assert result.boxed_volume == D("0.60")
    assert result.total_volume == D("4.40")
    assert lines(result) == [
        ("cinta_adhesiva", 1, "rollo"),
        ("rotulador", 1, "unidad"),
        ("etiqueta", 9, "unidad"),
        ("film_estirable", 1, "rollo"),
        ("manta_proteccion", 2, "unidad"),
    ]
    assert result.warnings == frozenset()
    assert (result.rules_version, result.catalog_version) == ("1.0.0", "2.0.0")


def test_regression_example_b_cocina_with_real_rules(real_use_case):
    result = estimate(
        real_use_case,
        "Cocina",
        RoomType.COCINA,
        ("frigorifico", 1),
        ("lavavajillas", 1),
        ("microondas", 1),
    )
    assert dict(result.rooms[0].boxes) == {"pequena": 0, "mediana": 10, "grande": 0}
    assert result.rooms[0].fragile_boxes == 8
    assert dict(result.boxes_to_buy) == {"pequena": 0, "mediana": 11, "grande": 0}
    assert result.furniture_volume == D("1.46")
    assert result.boxed_volume == D("0.61")
    assert result.total_volume == D("2.07")
    assert lines(result) == [
        ("cinta_adhesiva", 1, "rollo"),
        ("rotulador", 1, "unidad"),
        ("etiqueta", 11, "unidad"),
        ("plastico_burbuja", 3, "rollo"),
        ("papel_embalar", 8, "kg"),
        ("manta_proteccion", 1, "unidad"),
        ("cantonera", 4, "unidad"),
    ]
    assert result.warnings == frozenset()


def test_regression_ca05_minimalista_with_real_rules(real_use_case):
    result = estimate(
        real_use_case,
        "Dormitorio",
        RoomType.DORMITORIO,
        ("armario_2_puertas", 1),
        ("mesita_noche", 2),
        ("cama_doble", 1),
        level=ContentLevel.MINIMALISTA,
    )
    assert result.rooms[0].boxes[BoxSize.GRANDE] == 3
    assert result.furniture_volume == D("3.80")


def test_regression_every_room_type_has_boxes_with_real_rules(real_use_case):
    for room_type in RoomType:
        result = estimate(real_use_case, "H", room_type)
        assert sum(result.rooms[0].boxes.values()) > 0, room_type  # sin ROOM_WITHOUT_BOXES
        assert result.warnings == frozenset()
