"""Registro de las herramientas de lectura en la composición (spec 07b §10.2, AC-11, AC-12)."""

import json

import pytest

from moveeasy.application.assistant.read_tools.support import ToolLimits
from moveeasy.application.assistant.tools import AssistantTool
from moveeasy.infrastructure.config import Settings
from moveeasy.interfaces.api.composition import build_adapters

READ_TOOLS_07B = [
    "explain_box_estimate",
    "get_box_contents",
    "get_room_objects",
    "list_boxes",
    "list_fragile_items",
    "list_rooms",
]
CHECKLIST_TOOLS_07C = [
    "get_move_overview",
    "get_task_details",
    "get_upcoming_tasks",
    "list_checklist_tasks",
    "search_checklist_tasks",
]
NAMES = sorted(READ_TOOLS_07B + CHECKLIST_TOOLS_07C)


def registry(**settings):
    adapters = build_adapters(Settings(app_env="dev", **settings))
    return adapters.assistant_factory._tools  # noqa: SLF001


def test_the_eleven_read_tools_are_registered_with_unique_names():
    tools = registry()
    assert not tools.is_empty()
    assert [spec.name for spec in tools.specs()] == NAMES  # ordenadas y sin duplicados


def test_every_tool_schema_is_a_closed_object_without_user_id():
    for spec in registry().specs():
        schema = spec.input_schema
        assert schema["type"] == "object" and schema["additionalProperties"] is False
        assert "user_id" not in schema["properties"] and "user_id" not in json.dumps(schema)
        assert set(schema["required"]) <= set(schema["properties"])
        assert spec.description.strip() and spec.name == spec.name.lower()


def test_tools_are_registered_once_and_unknown_names_do_not_resolve():
    tools = registry()
    assert tools.get("delete_room") is None and tools.get("list_rooms") is not None
    assert isinstance(tools.get("list_boxes"), AssistantTool)
    with pytest.raises(ValueError):
        tools.register(tools.get("list_rooms"))  # nombre duplicado


def test_07c_the_five_checklist_tools_are_registered_and_never_take_user_id_or_move_id():
    tools = registry()
    for name in CHECKLIST_TOOLS_07C:
        schema = tools.get(name).spec.input_schema  # type: ignore[union-attr]
        assert schema["additionalProperties"] is False, name
        assert "user_id" not in json.dumps(schema) and "move_id" not in json.dumps(schema), name


def test_07c_the_checklist_tools_use_the_same_limits_as_the_07b_ones():
    tools = registry(assistant_tool_max_items=7, assistant_tool_max_result_chars=1234)
    assert tools.get("list_checklist_tasks")._limits == ToolLimits(7, 1234)  # noqa: SLF001
    assert tools.get("search_checklist_tasks")._limits == ToolLimits(7, 1234)  # noqa: SLF001


def test_the_limits_come_from_the_settings():
    tools = registry(assistant_tool_max_items=7, assistant_tool_max_result_chars=1234)
    limits = tools.get("list_rooms")._limits  # noqa: SLF001
    assert limits == ToolLimits(7, 1234)


@pytest.mark.parametrize(
    "overrides",
    [
        {"assistant_agent_max_steps": 0},
        {"assistant_agent_max_tool_calls": 0},
        {"assistant_tool_timeout_s": 0},
        {"assistant_tool_max_items": 0},
        {"assistant_tool_max_result_chars": 10},
    ],
)
def test_the_new_settings_are_validated(overrides):
    with pytest.raises(ValueError):
        Settings(app_env="dev", **overrides)


def test_the_defaults_are_the_ones_of_the_spec():
    settings = Settings(app_env="dev")
    assert (
        settings.assistant_agent_max_steps,
        settings.assistant_agent_max_tool_calls,
        settings.assistant_tool_timeout_s,
        settings.assistant_tool_max_items,
        settings.assistant_tool_max_result_chars,
    ) == (4, 6, 5, 50, 6000)


def test_every_registered_tool_has_fixed_status_labels():
    """AC-09: el cliente solo ve etiquetas de este mapa; sin etiqueta no se vería la herramienta."""
    from moveeasy.application.assistant.read_tools.labels import TOOL_LABELS

    assert sorted(TOOL_LABELS) == sorted(spec.name for spec in registry().specs())
