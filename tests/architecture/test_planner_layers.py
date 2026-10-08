"""Spec 09 §12 y CA-13: capas del planificador y puerto de lectura para la 07c."""

import ast
import inspect
import re
from pathlib import Path

from moveeasy.application.planner import ports
from moveeasy.application.planner.ports import ChecklistReader, ChecklistRepository

SRC = Path(__file__).resolve().parents[2] / "src" / "moveeasy"
FORBIDDEN = {"fastapi", "starlette", "sqlalchemy", "asyncpg", "reportlab", "google", "langgraph"}
WRITE_VERBS = ("add", "save", "delete", "create", "update", "remove", "apply", "insert", "set")


def abstract_methods(cls: type) -> set[str]:
    return {
        name for name, fn in inspect.getmembers(cls) if getattr(fn, "__isabstractmethod__", False)
    }


def test_ca13_checklist_reader_only_reads_and_every_method_takes_the_owner():
    methods = abstract_methods(ChecklistReader)
    assert methods == {"get_item", "list_items"}
    for name in methods:
        assert not name.startswith(WRITE_VERBS)
        assert "owner_id" in inspect.signature(getattr(ChecklistReader, name)).parameters


def test_ca13_the_reader_does_not_inherit_the_write_port():
    assert ChecklistRepository not in ChecklistReader.__mro__
    assert issubclass(
        ChecklistRepository, ChecklistReader
    )  # la escritura extiende la lectura, no al revés
    assert ports.ChecklistReader.__module__ == "moveeasy.application.planner.ports"


def test_the_07c_ready_reader_has_no_dependency_on_write_models():
    tree = ast.parse(inspect.getsource(ports))
    reader = next(
        n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ChecklistReader"
    )
    names = {n.id for n in ast.walk(reader) if isinstance(n, ast.Name)}
    assert not names & {"ChecklistChanges", "ChecklistRepository", "PlannerRepository"}


def forbidden_imports(paths: list[Path]) -> list[str]:
    found = []
    for path in paths:
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            else:
                continue
            found += [f"{path.name}: {n}" for n in names if n.split(".")[0] in FORBIDDEN]
    return found


def test_planner_domain_and_application_do_not_import_frameworks_or_providers():
    files = [SRC / "domain" / n for n in ("planner.py", "planner_rules.py", "planner_catalog.py")]
    files += list((SRC / "application" / "planner").glob("*.py"))
    assert len(files) >= 7 and forbidden_imports(files) == []


def test_the_planner_has_no_llm_dependency_anywhere_in_its_modules():
    """D3: toda la personalización es determinista; ningún módulo importa un LLM."""
    files = [SRC / "domain" / n for n in ("planner.py", "planner_rules.py", "planner_catalog.py")]
    files += list((SRC / "application" / "planner").glob("*.py"))
    for path in files:
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import | ast.ImportFrom):
                imported = (node.module or "") if isinstance(node, ast.ImportFrom) else ""
                imported += " ".join(a.name for a in node.names)
                assert not re.search(r"llm|gemini|genai|langgraph|assistant", imported.lower()), (
                    path.name
                )


# --- Rutas (spec 09 §6, CA-8) ---------------------------------------------------------------

EXPECTED_ROUTES = {
    ("PUT", "/api/v1/moves/{move_id}/planner"),
    ("GET", "/api/v1/moves/{move_id}/planner"),
    ("DELETE", "/api/v1/moves/{move_id}/planner"),
    ("GET", "/api/v1/moves/{move_id}/planner/items"),
    ("POST", "/api/v1/moves/{move_id}/planner/items"),
    ("PATCH", "/api/v1/moves/{move_id}/planner/items/{item_id}"),
    ("DELETE", "/api/v1/moves/{move_id}/planner/items/{item_id}"),
    ("POST", "/api/v1/moves/{move_id}/planner/regenerate"),
    ("GET", "/api/v1/moves/{move_id}/planner/progress"),
}


def test_planner_routes_exist_are_private_and_never_take_a_user_id():
    from moveeasy.infrastructure.config import Settings
    from moveeasy.main import create_app
    from tests.integration.auth.test_route_protection import (
        PUBLIC_ALWAYS,
        PUBLIC_DEV_ONLY,
        flatten,
        unprotected_routes,
    )

    app = create_app(Settings(_env_file=None, app_env="dev"))
    found = {
        (m, r.path.replace(":uuid", ""))  # type: ignore[attr-defined]
        for r in flatten(app.routes)
        for m in (getattr(r, "methods", None) or ())
        if m not in ("HEAD", "OPTIONS") and "/planner" in r.path  # type: ignore[attr-defined]
    }
    assert found == EXPECTED_ROUTES
    assert not any(p in path for _, path in found for p in ("user_id", "owner"))
    assert unprotected_routes(app, PUBLIC_ALWAYS | PUBLIC_DEV_ONLY) == []


def test_07c_planner_reader_only_reads_and_the_repository_extends_it():
    from moveeasy.application.planner.ports import PlannerReader, PlannerRepository

    assert abstract_methods(PlannerReader) == {"get"}
    assert "owner_id" in inspect.signature(PlannerReader.get).parameters
    assert (
        issubclass(PlannerRepository, PlannerReader)
        and PlannerReader not in PlannerRepository.__bases__[1:]
    )
    assert PlannerRepository not in PlannerReader.__mro__
