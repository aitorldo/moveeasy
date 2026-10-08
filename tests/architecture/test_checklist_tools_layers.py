"""Reglas de arquitectura de las herramientas del checklist (spec 07c §4, AC-11, AC-12, D1, D2).

Comprobaciones estáticas (AST) sobre `application/assistant/read_tools/checklist/`, reutilizando el
detector de la 07b, más la comprobación de que los puertos de la lista blanca son de solo lectura.
"""

import ast
import inspect
from pathlib import Path

import pytest

from moveeasy.application.assistant.read_tools import checklist as checklist_package
from moveeasy.application.planner.calendar import LocalCalendar
from moveeasy.application.planner.ports import ChecklistReader, PlannerReader
from moveeasy.application.ports import TaskCatalogRepository
from tests.architecture.test_read_tools_layers import (
    ALLOWED_PLANNER_IMPORTS,
    imported_names,
    user_id_literals,
    write_call_offenders,
    write_port_offenders,
)

SRC = Path(__file__).resolve().parents[2] / "src" / "moveeasy"
PACKAGE = SRC / "application" / "assistant" / "read_tools" / "checklist"
WRITE_VERBS = (
    "add",
    "save",
    "delete",
    "create",
    "update",
    "remove",
    "apply",
    "insert",
    "set",
    "put",
)


def files() -> list[Path]:
    return sorted(PACKAGE.rglob("*.py"))


def abstract_names(cls: type) -> set[str]:
    return {n for n, f in inspect.getmembers(cls) if getattr(f, "__isabstractmethod__", False)}


def public_methods(cls: type) -> set[str]:
    return {n for n, f in inspect.getmembers(cls, inspect.isfunction) if not n.startswith("_")}


# --- El paquete existe y cumple las reglas de la 07b ---------------------------------------------


def test_the_checklist_tools_package_exists_inside_the_07b_read_tools_package():
    assert PACKAGE.is_dir() and (PACKAGE / "__init__.py").exists()
    assert checklist_package.__name__.startswith("moveeasy.application.assistant.read_tools.")
    assert len(files()) >= 7


def test_ac12_the_checklist_package_imports_no_write_port_use_case_or_infrastructure():
    offenders = {p.name: write_port_offenders(p.read_text("utf-8")) for p in files()}
    assert {k: v for k, v in offenders.items() if v} == {}


def test_ac12_the_checklist_package_never_calls_a_write_method():
    offenders = {p.name: write_call_offenders(p.read_text("utf-8")) for p in files()}
    assert {k: v for k, v in offenders.items() if v} == {}


def test_ac12_no_checklist_tool_names_user_id_as_a_schema_or_argument_key():
    assert {
        p.name: user_id_literals(p.read_text("utf-8"))
        for p in files()
        if user_id_literals(p.read_text("utf-8"))
    } == {}


def test_d10_no_checklist_module_declares_a_move_id_argument_or_schema_key():
    for path in files():
        literals = [
            n.value for n in ast.walk(ast.parse(path.read_text("utf-8")))
            if isinstance(n, ast.Constant) and n.value == "move_id"
        ]  # fmt: skip
        assert literals == [], path.name


# --- Lista blanca explícita (spec 07c §4) -------------------------------------------------------


def test_the_planner_imports_of_the_package_are_a_subset_of_the_explicit_whitelist():
    found = {
        (module, name)
        for path in files()
        for module, name in imported_names(path.read_text("utf-8"))
        if module.startswith("moveeasy.application.planner")
    }
    assert found and found <= ALLOWED_PLANNER_IMPORTS


@pytest.mark.parametrize(
    "forbidden",
    [
        "from moveeasy.application.planner.ports import ChecklistRepository",
        "from moveeasy.application.planner.ports import PlannerRepository",
        "from moveeasy.application.planner.ports import PlanFactsProvider",
        "from moveeasy.application.planner.ports import ChecklistChanges",
        "from moveeasy.application.planner.ports import ChecklistReader, ChecklistRepository",
        "from moveeasy.application.planner.planner import UpsertPlanner",
        "from moveeasy.application.planner.planner import RegenerateChecklist",
        "from moveeasy.application.planner.items import UpdateItem",
        "from moveeasy.application.planner.items import CreateCustomItem",
        "from moveeasy.application.planner.items import DeleteCustomItem",
        "from moveeasy.application.planner import planner",
        "from moveeasy.infrastructure.persistence import planner_repositories",
        "from moveeasy.application.ports import ItemRepository",
    ],
)
def test_ac12_importing_any_write_port_or_planner_use_case_makes_the_rule_fail(forbidden, tmp_path):
    """Test negativo: un módulo del paquete que importara escritura haría fallar la regla."""
    module = tmp_path / "evil_tool.py"
    module.write_text(forbidden + "\n", "utf-8")
    assert write_port_offenders(module.read_text("utf-8")) != []


def test_the_whitelist_itself_passes_the_rule():
    source = (
        "from moveeasy.application.planner.ports import ChecklistReader, PlannerReader\n"
        "from moveeasy.application.planner.calendar import LocalCalendar\n"
        "from moveeasy.application.ports import MoveReader, TaskCatalogRepository\n"
    )
    assert write_port_offenders(source) == []


# --- Los puertos de la lista blanca son de solo lectura (condición de la aprobación) ------------


def test_every_whitelisted_port_is_read_only():
    assert abstract_names(ChecklistReader) == {"get_item", "list_items"}
    assert abstract_names(PlannerReader) == {"get"}
    assert abstract_names(TaskCatalogRepository) == {"get_catalog"}
    assert public_methods(LocalCalendar) == {"today", "local_date"}
    for cls in (ChecklistReader, PlannerReader, TaskCatalogRepository, LocalCalendar):
        for name in public_methods(cls):
            assert not name.startswith(WRITE_VERBS), (cls.__name__, name)


def test_reader_methods_that_touch_user_data_take_the_owner():
    for cls in (ChecklistReader, PlannerReader):
        for name in abstract_names(cls):
            assert "owner_id" in inspect.signature(getattr(cls, name)).parameters


# --- AC-11: el núcleo de la 07a/07b no conoce las herramientas nuevas --------------------------


def test_ac11_the_07a_07b_core_does_not_import_the_checklist_tools():
    for name in ("ask_assistant.py", "ports.py", "tools.py", "llm.py", "rag.py", "quota.py"):
        modules = [
            m
            for m, _ in imported_names(
                (SRC / "application" / "assistant" / name).read_text("utf-8")
            )
        ]
        assert not any("checklist" in module for module in modules), name
    agent = (SRC / "infrastructure" / "assistant_agent.py").read_text("utf-8")
    assert "checklist" not in agent.lower().replace("checklist_", "")  # ni nombres de herramientas
    for tool in (
        "get_move_overview",
        "list_checklist_tasks",
        "get_upcoming_tasks",
        "get_task_details",
    ):
        assert tool not in agent
