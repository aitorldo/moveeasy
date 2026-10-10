"""Spec 11 §10, §15 y AC-16: capas del presupuesto, puerto de lectura y cero dependencias nuevas."""

import ast
import inspect
from pathlib import Path

from moveeasy.application.budget.ports import BudgetInputsReader, BudgetInputsRepository

SRC = Path(__file__).resolve().parents[2] / "src" / "moveeasy"
ROOT = SRC.parents[1]
FORBIDDEN = {
    "fastapi", "starlette", "sqlalchemy", "asyncpg", "httpx", "requests", "aiohttp", "pydantic",
    "reportlab", "google", "langgraph", "geopy", "shapely", "pyproj", "geopandas", "haversine",
}  # fmt: skip
BUDGET_FILES = [
    SRC / "domain" / "budget.py",
    SRC / "domain" / "budget_tariff.py",
    SRC / "domain" / "geo.py",
    *sorted((SRC / "application" / "budget").glob("*.py")),
]
WRITE_VERBS = ("add", "save", "delete", "create", "update", "remove", "upsert", "insert", "set")


def imported(path: Path) -> list[str]:
    names = []
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names.append(node.module or "")
    return names


def test_domain_and_application_of_the_budget_import_no_framework_or_geo_library():
    found = [
        f"{p.name}: {n}" for p in BUDGET_FILES for n in imported(p) if n.split(".")[0] in FORBIDDEN
    ]
    assert found == []


def test_the_budget_files_exist_and_are_checked():
    assert len(BUDGET_FILES) >= 6 and all(p.exists() for p in BUDGET_FILES)


def abstract_methods(cls: type) -> set[str]:
    return {n for n, fn in inspect.getmembers(cls) if getattr(fn, "__isabstractmethod__", False)}


def test_ac16_budget_inputs_reader_has_no_write_methods_and_filters_by_owner():
    methods = abstract_methods(BudgetInputsReader)
    assert methods == {"get"}
    assert not any(name.startswith(WRITE_VERBS) for name in methods)
    assert "owner_id" in inspect.signature(BudgetInputsReader.get).parameters


def test_ac16_the_write_port_extends_the_reader_and_not_the_other_way_round():
    assert issubclass(BudgetInputsRepository, BudgetInputsReader)
    assert BudgetInputsRepository not in BudgetInputsReader.__mro__


def test_no_geographic_or_http_dependency_was_added_for_the_budget():
    text = (ROOT / "requirements.txt").read_text("utf-8").lower()
    for name in ("geopy", "shapely", "pyproj", "geopandas", "haversine", "geographiclib"):
        assert name not in text


def test_the_budget_never_calls_an_external_service():
    for path in BUDGET_FILES:
        source = path.read_text("utf-8")
        assert "http://" not in source and "https://" not in source, path.name
