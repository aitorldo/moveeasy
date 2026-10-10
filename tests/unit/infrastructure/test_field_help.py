"""JsonFieldHelpCatalog (spec 07a §9): esquema estricto y el catálogo real de `data/`."""

import copy
import json
import re
from pathlib import Path

import pytest

from moveeasy.infrastructure.field_help import (
    DEFAULT_FIELD_HELP_PATH,
    FieldHelpLoadError,
    JsonFieldHelpCatalog,
)

FIELD = {
    "field_id": "move_name",
    "label": "Nombre",
    "description": "El nombre de la mudanza.",
    "examples": ["Mudanza a Valencia"],
    "common_mistakes": [],
}


def write(tmp_path: Path, data) -> Path:
    path = tmp_path / "field_help.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def valid(**overrides):
    base = {
        "version": "1.0.0",
        "routes": {"/moves": {"fields": [copy.deepcopy(FIELD)]}, "/": {"fields": []}},
    }
    base.update(overrides)
    return base


def test_a_valid_catalog_exposes_help_by_route_and_field(tmp_path):
    catalog = JsonFieldHelpCatalog(write(tmp_path, valid()))
    assert catalog.get("/moves", "move_name").label == "Nombre"
    assert catalog.get("/moves", "nada") is None and catalog.get("/otra", "move_name") is None
    assert [h.field_id for h in catalog.list_for_route("/moves")] == ["move_name"]
    assert catalog.list_for_route("/") == () and catalog.list_for_route("/x") == ()
    assert catalog.known_routes() == {"/moves": frozenset({"move_name"}), "/": frozenset()}
    assert catalog.version == "1.0.0"


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda d: d.update(extra=1), "claves no admitidas"),
        (lambda d: d.update(version="1.0"), "semver"),
        (lambda d: d.update(routes={}), "no puede estar vacío"),
        (lambda d: d["routes"].update({"moves": {"fields": []}}), "ruta mal formada"),
        (lambda d: d["routes"]["/moves"]["fields"].append(dict(FIELD)), "repetido"),
        (
            lambda d: d["routes"]["/moves"]["fields"][0].update(field_id="Mal Id"),
            "field_id inválido",
        ),
        (lambda d: d["routes"]["/moves"]["fields"][0].update(label=" "), "label"),
        (lambda d: d["routes"]["/moves"]["fields"][0].update(description="x" * 701), "description"),
        (lambda d: d["routes"]["/moves"]["fields"][0].update(examples="uno"), "examples"),
        (lambda d: d["routes"]["/moves"]["fields"][0].update(examples=["a"] * 6), "examples"),
        (
            lambda d: d["routes"]["/moves"]["fields"][0].update(common_mistakes=[""]),
            "common_mistakes",
        ),
        (lambda d: d["routes"]["/moves"]["fields"][0].pop("examples"), "faltan"),
        (lambda d: d["routes"]["/moves"]["fields"][0].update(otro=1), "claves no admitidas"),
        (lambda d: d["routes"]["/moves"].update(extra=1), "claves no admitidas"),
    ],
)
def test_an_invalid_catalog_fails_naming_the_route_and_field(tmp_path, mutate, message):
    data = valid()
    mutate(data)
    with pytest.raises(FieldHelpLoadError, match=message):
        JsonFieldHelpCatalog(write(tmp_path, data))


def test_unreadable_files_fail_without_the_path(tmp_path):
    with pytest.raises(FieldHelpLoadError) as error:
        JsonFieldHelpCatalog(tmp_path / "no-existe.json")
    assert str(tmp_path) not in str(error.value)
    (tmp_path / "roto.json").write_text("{no es json", encoding="utf-8")
    with pytest.raises(FieldHelpLoadError):
        JsonFieldHelpCatalog(tmp_path / "roto.json")
    with pytest.raises(FieldHelpLoadError, match="objeto"):
        JsonFieldHelpCatalog(write(tmp_path, ["lista"]))


# --- El catálogo real ---------------------------------------------------------------------------


def test_the_versioned_catalog_loads_and_covers_the_known_screens():
    catalog = JsonFieldHelpCatalog(DEFAULT_FIELD_HELP_PATH)
    assert set(catalog.known_routes()) == {
        "/",
        "/login",
        "/register",
        "/account",
        "/analyze",
        "/packing",
        "/moves",
        "/moves/[id]",
        "/moves/[id]/rooms/[roomId]",
        "/moves/[id]/packing",
        "/moves/[id]/planner",  # spec 09
        "/moves/[id]/budget",  # spec 11
    }
    assert catalog.get("/moves", "move_date") is not None  # el ejemplo de la spec (§1)
    assert sum(len(f) for f in catalog.known_routes().values()) >= 30


def test_the_planner_screen_has_help_for_the_date_and_every_profile_question():
    catalog = JsonFieldHelpCatalog(DEFAULT_FIELD_HELP_PATH)
    fields = catalog.known_routes()["/moves/[id]/planner"]
    assert {
        "planner_move_date", "planner_moving_mode", "planner_housing_origin",
        "planner_elevator_origin", "planner_elevator_destination", "planner_change_municipality",
        "planner_has_pets", "planner_has_school_children", "planner_needs_storage",
    } <= fields  # fmt: skip


def test_every_help_text_is_in_spanish_and_never_asks_for_personal_data():
    catalog = JsonFieldHelpCatalog(DEFAULT_FIELD_HELP_PATH)
    for route in catalog.known_routes():
        for help_ in catalog.list_for_route(route):
            assert help_.description.rstrip().endswith("."), (route, help_.field_id)
            text = " ".join([help_.description, *help_.examples]).lower()
            assert "dni" not in text and "tarjeta" not in text, (route, help_.field_id)


@pytest.mark.parametrize(
    ("route", "field_id"),
    [("/analyze", "analyze_photo"), ("/moves/[id]/rooms/[roomId]", "room_photo")],
)
def test_photo_help_describes_the_mobile_flow_without_server_limits(route, field_id):
    """Spec 10 (CA-15, D11): cámara o galería, una foto cada vez, reducida y sin datos de ubicación;
    ningún límite del servidor copiado en el texto."""
    help_ = JsonFieldHelpCatalog(DEFAULT_FIELD_HELP_PATH).get(route, field_id)
    assert help_ is not None
    text = help_.description.lower()
    for needle in (
        "hacer foto",
        "galería",
        "una foto cada vez",
        "no se guarda",
        "ubicación",
        "quitarla o cambiarla",
    ):
        assert needle in text, needle
    assert not re.search(r"\d+\s*mb", text)  # el límite del servidor no se duplica (D11)
    assert any("por separado" in m for m in help_.common_mistakes)  # fotos de detalle


def test_the_catalog_version_was_bumped_for_the_photo_help():
    path = DEFAULT_FIELD_HELP_PATH
    version = json.loads(path.read_text("utf-8"))["version"]
    assert tuple(int(p) for p in version.split(".")) >= (1, 2, 0)


def test_the_budget_screen_has_help_for_every_form_field():
    """Spec 11 §11 y AC-14: cada campo del formulario del presupuesto tiene su ayuda."""
    fields = JsonFieldHelpCatalog(DEFAULT_FIELD_HELP_PATH).known_routes()["/moves/[id]/budget"]
    assert fields == {
        "budget_origin_municipality", "budget_destination_municipality", "budget_origin_floor",
        "budget_destination_floor", "budget_origin_elevator", "budget_destination_elevator",
        "budget_disassembly", "budget_diy_helpers", "budget_diy_helpers_paid",
        "budget_distance_override",
    }  # fmt: skip


def test_budget_help_never_asks_for_addresses_or_personal_data_and_says_municipality_only():
    catalog = JsonFieldHelpCatalog(DEFAULT_FIELD_HELP_PATH)
    municipality = catalog.get("/moves/[id]/budget", "budget_origin_municipality")
    assert municipality is not None and "nunca la dirección" in municipality.description
