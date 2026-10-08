"""Spec 09 §15 (Anexo B), CA-12 y caso límite 19: validación del catálogo de tareas."""

import copy

import pytest

from moveeasy.domain.exceptions import InvalidTaskCatalogError
from moveeasy.domain.planner import (
    AllOf,
    AnyOf,
    AppLink,
    Category,
    Leaf,
    Phase,
    Priority,
)
from moveeasy.domain.planner_catalog import parse_condition, validate_task_catalog

TOPICS = {"como-etiquetar-las-cajas", "dia-de-la-mudanza"}


def task(**over):
    base = {
        "id": "reservar-empresa",
        "title": "Reserva la empresa de mudanza",
        "description": "Confirma por escrito fecha y precio.",
        "phase": "2_months",
        "offset_days": -45,
        "category": "logistica",
        "priority": "high",
        "business_day": True,
        "sort_order": 10,
        "condition": {"field": "moving_mode", "op": "in", "value": ["company", "mixed"]},
        "guide_topic": None,
        "assistant_prompt": "¿Qué debo preguntar?",
        "app_link": None,
        "est_minutes": 30,
    }
    return {**base, **over}


def catalog(*tasks, version=1):
    return {"catalog_version": version, "tasks": list(tasks) or [task()]}


def validate(raw):
    return validate_task_catalog(raw, TOPICS)


def test_a_valid_catalog_is_converted_to_typed_templates():
    result = validate(catalog(task(guide_topic="dia-de-la-mudanza", app_link="box_labels")))
    (t,) = result.tasks
    assert result.version == 1 and t.phase is Phase.TWO_MONTHS and t.priority is Priority.HIGH
    assert t.category is Category.LOGISTICA and t.app_link is AppLink.BOX_LABELS
    assert t.condition == Leaf("moving_mode", "in", ("company", "mixed"))


@pytest.mark.parametrize(
    ("phase", "offset"),
    [("2_months", -61), ("2_months", -30), ("1_month", -31), ("1_month", -7), ("1_week", 0),
     ("d_day", 1), ("d_day", -1), ("after", 0), ("after", 61)],
)  # fmt: skip
def test_case19_offset_outside_the_phase_range_fails(phase, offset):
    with pytest.raises(InvalidTaskCatalogError, match="offset_days"):
        validate(catalog(task(phase=phase, offset_days=offset)))


@pytest.mark.parametrize(
    ("phase", "offset"),
    [("2_months", -60), ("2_months", -31), ("1_month", -30), ("1_month", -8), ("1_week", -7),
     ("1_week", -1), ("d_day", 0), ("after", 1), ("after", 60)],
)  # fmt: skip
def test_phase_range_boundaries_are_inclusive(phase, offset):
    assert validate(catalog(task(phase=phase, offset_days=offset)))


def test_case19_duplicate_ids_fail():
    with pytest.raises(InvalidTaskCatalogError, match="id duplicado"):
        validate(catalog(task(), task(sort_order=20)))


@pytest.mark.parametrize(
    "bad", ["Mayusculas", "con espacios", "bajo_guion", "-inicio", "fin-", "", "x" * 61]
)
def test_ids_must_be_kebab_case(bad):
    with pytest.raises(InvalidTaskCatalogError, match="kebab-case"):
        validate(catalog(task(id=bad)))


def test_case19_nonexistent_guide_topic_fails_and_null_is_fine():
    with pytest.raises(InvalidTaskCatalogError, match="guide_topic"):
        validate(catalog(task(guide_topic="no-existe")))
    assert validate(catalog(task(guide_topic=None)))


def test_case19_field_outside_the_whitelist_fails():
    for field in ("__class__", "user_id", "facts.secret", "email", 3):
        with pytest.raises(InvalidTaskCatalogError, match="campo no permitido"):
            validate(catalog(task(condition={"field": field, "op": "eq", "value": "x"})))


@pytest.mark.parametrize(
    "cond",
    [
        {"field": "moving_mode", "op": "gte", "value": 3},
        {"field": "has_pets", "op": "eq", "value": True},
        {"field": "facts.total_boxes", "op": "in", "value": ["x"]},
        {"field": "moving_mode", "op": "eval", "value": "1+1"},
        {"field": "moving_mode", "op": "in", "value": ["company", "inventado"]},
        {"field": "moving_mode", "op": "in", "value": []},
        {"field": "moving_mode", "op": "in", "value": [["company"]]},
        {"field": "moving_mode", "op": "eq", "value": {"a": 1}},
        {"field": "moving_mode", "op": "eq", "value": ["company"]},
        {"field": "has_pets", "op": "is_true", "value": True},
        {"field": "facts.total_boxes", "op": "gte", "value": -1},
        {"field": "facts.total_boxes", "op": "gte", "value": True},
        {"field": "facts.total_boxes", "op": "gte", "value": "60"},
        {"field": "has_pets", "op": "is_true", "extra": 1},
        {"all": []},
        {"all": [{"field": "has_pets", "op": "is_true"}], "any": []},
        {"not": {"field": "has_pets", "op": "is_true"}},
        "has_pets",
    ],
)
def test_case19_operators_values_and_shapes_are_checked(cond):
    with pytest.raises(InvalidTaskCatalogError):
        validate(catalog(task(condition=cond)))


def test_conditions_parse_into_all_any_and_leaves():
    cond = parse_condition(
        "x",
        {
            "all": [
                {"field": "has_pets", "op": "is_true"},
                {"any": [{"field": "elevator_origin", "op": "eq", "value": "yes"}]},
                {"field": "facts.total_boxes", "op": "gte", "value": 60},
            ]
        },
    )
    assert cond == AllOf(
        (
            Leaf("has_pets", "is_true"),
            AnyOf((Leaf("elevator_origin", "eq", "yes"),)),
            Leaf("facts.total_boxes", "gte", 60),
        )
    )


def test_conditions_are_depth_limited():
    deep = {"field": "has_pets", "op": "is_true"}
    for _ in range(6):
        deep = {"all": [deep]}
    with pytest.raises(InvalidTaskCatalogError, match="profunda"):
        validate(catalog(task(condition=deep)))


@pytest.mark.parametrize(
    "over",
    [
        {"title": ""}, {"title": "   "}, {"title": "x" * 121}, {"description": ""},
        {"description": "x" * 401}, {"title": "con\x00control"}, {"assistant_prompt": ""},
        {"assistant_prompt": "x" * 201}, {"priority": "urgent"}, {"phase": "1_year"},
        {"category": "otra"}, {"app_link": "https://x"}, {"business_day": "yes"},
        {"sort_order": -1}, {"sort_order": True}, {"est_minutes": 0}, {"est_minutes": 481},
        {"est_minutes": "30"}, {"offset_days": "x"}, {"offset_days": True},
    ],
)  # fmt: skip
def test_invalid_fields_fail_naming_the_task(over):
    with pytest.raises(InvalidTaskCatalogError, match="reservar-empresa"):
        validate(catalog(task(**over)))


def test_missing_and_unknown_keys_fail():
    missing = task()
    del missing["phase"]
    with pytest.raises(InvalidTaskCatalogError, match="faltan"):
        validate(catalog(missing))
    with pytest.raises(InvalidTaskCatalogError, match="sobran"):
        validate(catalog(task(extra="x")))


@pytest.mark.parametrize(
    "raw",
    [None, [], {}, {"catalog_version": 1}, {"catalog_version": 0, "tasks": [task()]},
     {"catalog_version": "1", "tasks": [task()]}, {"catalog_version": 1, "tasks": []},
     {"catalog_version": 1, "tasks": "x"}, {"catalog_version": 1, "tasks": [1]},
     {"catalog_version": 1, "tasks": [task()], "x": 1}],
)  # fmt: skip
def test_the_catalog_envelope_is_checked(raw):
    with pytest.raises(InvalidTaskCatalogError):
        validate(raw)


def test_validation_does_not_mutate_the_input():
    raw = catalog(task())
    before = copy.deepcopy(raw)
    validate(raw)
    assert raw == before
