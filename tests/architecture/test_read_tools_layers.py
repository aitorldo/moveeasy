"""Reglas de arquitectura de las herramientas de lectura (spec 07b §4, AC-11, AC-12, LLM06).

Comprobaciones estáticas (AST) sobre `application/assistant/read_tools/`. Hay también pruebas de que
el propio detector funciona (si dejara de detectar, el resto pasaría en falso).
"""

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "moveeasy"
PACKAGE = SRC / "application" / "assistant" / "read_tools"

# Puertos de solo lectura que las herramientas SÍ pueden importar (07b-D-B8, D-B15)
ALLOWED_PORTS = {
    "MoveReader",
    "RoomReader",
    "ItemReader",
    "PackingRulesRepository",
    "TaskCatalogRepository",  # 07c: solo `get_catalog()` (test_checklist_tools_layers)
}
# Spec 07c §4: lista BLANCA explícita de lo que las herramientas del checklist importan de la 09.
# No se relaja la prohibición general sobre `moveeasy.application.planner.*`: lo que no esté aquí
# (ChecklistRepository, PlannerRepository, PlanFactsProvider, los casos de uso...) sigue prohibido.
ALLOWED_PLANNER_IMPORTS = {
    ("moveeasy.application.planner.ports", "ChecklistReader"),
    ("moveeasy.application.planner.ports", "PlannerReader"),
    ("moveeasy.application.planner.calendar", "LocalCalendar"),
}
# Casos de uso que las herramientas pueden reutilizar (no calculan nada propio, 07b-D4)
ALLOWED_USE_CASES = {"moveeasy.application.build_packing_plan"}
# Todo lo que sea un puerto con escritura o el estado de otros módulos
WRITE_NAME_SUFFIXES = ("Repository", "Store", "Writer")
WRITE_CALLS = {
    "add",
    "add_with_limit",
    "save",
    "delete",
    "import_items",
    "set_quota_override",
    "replace_document",
    "delete_document",
    "reserve_with_global_cap",
    "release_with_global_cap",
    "execute_write",
    "commit",
    "flush",
}


def imported_names(source: str) -> list[tuple[str, str]]:
    """(módulo, nombre) de cada import; para `import x` el nombre es ''."""
    out: list[tuple[str, str]] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            out += [(a.name, "") for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            out += [(node.module or "", a.name) for a in node.names]
    return out


def write_port_offenders(source: str) -> list[str]:
    bad = []
    for module, name in imported_names(source):
        if (module, name) in ALLOWED_PLANNER_IMPORTS:
            continue
        if module.startswith(("moveeasy.infrastructure", "moveeasy.interfaces")):
            bad.append(f"{module}.{name}".rstrip("."))
        elif module == "moveeasy.application.ports" and (
            name not in ALLOWED_PORTS and name.endswith(WRITE_NAME_SUFFIXES)
        ):
            bad.append(f"{module}.{name}")
        elif module.startswith("moveeasy.application.") and not module.startswith(
            ("moveeasy.application.assistant", "moveeasy.application.ports")
        ):
            if module not in ALLOWED_USE_CASES and module not in {
                "moveeasy.application.dto",
                "moveeasy.application.errors",
            }:
                bad.append(f"{module}.{name}".rstrip("."))
    return bad


def write_call_offenders(source: str) -> list[str]:
    return [
        node.func.attr
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in WRITE_CALLS
    ]


def user_id_literals(source: str) -> list[str]:
    """Cadenas `"user_id"` (clave de esquema o de argumentos). `context.user_id` no cuenta."""
    return [
        node.value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and node.value == "user_id"
    ]


def package_files() -> list[Path]:
    return sorted(PACKAGE.rglob("*.py"))


# --- El detector funciona ------------------------------------------------------------------------


def test_the_detector_flags_write_ports_infrastructure_and_write_calls():
    assert write_port_offenders("from moveeasy.application.ports import RoomRepository")
    assert write_port_offenders("from moveeasy.application.ports import UserRepository, MoveReader")
    assert write_port_offenders("from moveeasy.infrastructure.persistence import x")
    assert write_port_offenders("from moveeasy.application.inventory import CreateMove")
    assert write_port_offenders("from moveeasy.application.ports import KnowledgeStore")
    assert write_call_offenders("await repo.save(x)") == ["save"]
    assert write_call_offenders("await items.add_with_limit(i, 3)") == ["add_with_limit"]
    assert user_id_literals('{"properties": {"user_id": {}}}') == ["user_id"]


def test_the_detector_accepts_what_the_spec_allows():
    ok = (
        "from moveeasy.application.ports import MoveReader, RoomReader, ItemReader, "
        "PackingRulesRepository\n"
        "from moveeasy.application.build_packing_plan import BuildPackingPlan\n"
        "from moveeasy.application.assistant.tools import ToolContext\n"
        "from moveeasy.domain.inventory import Move\n"
    )
    assert write_port_offenders(ok) == []
    assert (
        write_call_offenders("await rooms.get(owner, room_id)\nawait items.list_by_room(o, r)")
        == []
    )
    assert user_id_literals("owner = context.user_id") == []


# --- Las reglas, sobre el paquete real -----------------------------------------------------------


def test_the_read_tools_package_exists():
    assert PACKAGE.is_dir() and (PACKAGE / "__init__.py").exists()


def test_no_read_tool_imports_a_write_port_a_write_use_case_or_infrastructure():
    """07b §4: «ninguna herramienta puede importar un puerto con métodos de escritura»."""
    offenders = {p.name: write_port_offenders(p.read_text("utf-8")) for p in package_files()}
    assert {k: v for k, v in offenders.items() if v} == {}


def test_no_read_tool_calls_a_write_method():
    offenders = {p.name: write_call_offenders(p.read_text("utf-8")) for p in package_files()}
    assert {k: v for k, v in offenders.items() if v} == {}


def test_no_read_tool_mentions_user_id_as_a_schema_or_argument_key():
    """07b-D2 / §4: ningún `input_schema` ni argumento lleva `user_id`."""
    offenders = {p.name: user_id_literals(p.read_text("utf-8")) for p in package_files()}
    assert {k: v for k, v in offenders.items() if v} == {}


def test_the_07a_core_does_not_know_the_read_tools():
    """AC-11: `AskAssistant`, los puertos y el registro no cambian al añadir herramientas."""
    for name in ("ask_assistant.py", "ports.py", "tools.py", "llm.py", "rag.py", "quota.py"):
        imports = [
            m
            for m, _ in imported_names(
                (SRC / "application" / "assistant" / name).read_text("utf-8")
            )
        ]
        assert not any("read_tools" in module for module in imports), name
