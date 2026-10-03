"""Los contratos de import-linter son la regla de Clean Architecture hecha check (spec 00 A6,
spec deployment CA-9). Estos tests comprueban que se cumplen, que la configuración no pierde
ninguna librería prohibida y que el detector funciona de verdad."""

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
INNER_LAYERS = ("domain", "application")
# google = SDK de Gemini; jwt = PyJWT; argon2 = argon2-cffi (spec 03, CA-9)
MUST_FORBID = {
    "fastapi",
    "sqlalchemy",
    "asyncpg",
    "google",
    "jwt",
    "argon2",
    "alembic",
    "email_validator",
}


def lint_imports_command() -> list[str]:
    candidate = Path(sys.executable).parent / "lint-imports"
    return (
        [str(candidate)] if candidate.exists() else [shutil.which("lint-imports") or "lint-imports"]
    )


def run_lint_imports(cwd: Path, src: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - comando fijo (lint-imports del propio entorno)
        [*lint_imports_command(), "--no-cache"],  # los tests no escriben en el repo
        cwd=cwd,
        env={**os.environ, "PYTHONPATH": str(src)},
        capture_output=True,
        text=True,
        timeout=120,
    )


def contracts() -> list[dict]:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    return config["tool"]["importlinter"]["contracts"]


def test_repo_respects_every_import_contract():
    result = run_lint_imports(ROOT, ROOT / "src")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "0 broken" in result.stdout


def test_contracts_see_external_packages():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    assert config["tool"]["importlinter"]["include_external_packages"] is True


@pytest.mark.parametrize("layer", INNER_LAYERS)
def test_inner_layers_forbid_frameworks_and_drivers(layer):
    (contract,) = [c for c in contracts() if c["source_modules"] == [f"moveeasy.{layer}"]]
    assert contract["type"] == "forbidden"
    assert MUST_FORBID <= set(contract["forbidden_modules"])
    assert "moveeasy.infrastructure" in contract["forbidden_modules"]
    assert "moveeasy.interfaces" in contract["forbidden_modules"]


def test_application_may_depend_on_domain_but_domain_may_not_depend_on_application():
    domain = next(c for c in contracts() if c["source_modules"] == ["moveeasy.domain"])
    application = next(c for c in contracts() if c["source_modules"] == ["moveeasy.application"])
    assert "moveeasy.application" in domain["forbidden_modules"]
    assert "moveeasy.domain" not in application["forbidden_modules"]


@pytest.mark.parametrize("layer", INNER_LAYERS)
def test_import_linter_detects_injected_violations(layer, tmp_path):
    shutil.copytree(ROOT / "src", tmp_path / "src")
    shutil.copy(ROOT / "pyproject.toml", tmp_path / "pyproject.toml")
    violations = [
        "import fastapi",
        "import sqlalchemy",
        "import asyncpg",
        "from google import genai",
        "import pydantic",
        "from moveeasy import infrastructure",
        "from moveeasy import interfaces",
    ]
    (tmp_path / "src" / "moveeasy" / layer / "violation.py").write_text("\n".join(violations))

    result = run_lint_imports(tmp_path, tmp_path / "src")

    assert result.returncode != 0
    assert f"moveeasy.{layer}.violation" in result.stdout
    for forbidden in ("fastapi", "sqlalchemy", "asyncpg", "google", "pydantic"):
        assert f"-> {forbidden}" in result.stdout, (forbidden, result.stdout)
    assert "moveeasy.infrastructure" in result.stdout
    assert "moveeasy.interfaces" in result.stdout


def test_import_linter_detects_infrastructure_importing_interfaces(tmp_path):
    shutil.copytree(ROOT / "src", tmp_path / "src")
    shutil.copy(ROOT / "pyproject.toml", tmp_path / "pyproject.toml")
    (tmp_path / "src" / "moveeasy" / "infrastructure" / "violation.py").write_text(
        "from moveeasy.interfaces.api import errors\n"
    )
    result = run_lint_imports(tmp_path, tmp_path / "src")
    assert result.returncode != 0
    assert "infrastructure no depende de interfaces" in result.stdout
