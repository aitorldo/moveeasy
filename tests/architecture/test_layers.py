import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "moveeasy"
FORBIDDEN = {"fastapi", "sqlalchemy", "google", "reportlab"}


def forbidden_imports(layer: str, forbidden: set[str]) -> list[str]:
    found = []
    for path in (SRC / layer).rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            else:
                continue
            found += [
                f"{path.relative_to(SRC)}: {n}" for n in names if n.split(".")[0] in forbidden
            ]
    return found


def test_a6_domain_does_not_import_framework_or_providers():
    assert forbidden_imports("domain", FORBIDDEN) == []


def test_application_does_not_import_framework_or_providers():
    assert forbidden_imports("application", FORBIDDEN) == []


def test_a6_detector_catches_violations(tmp_path, monkeypatch):
    layer = tmp_path / "domain"
    layer.mkdir()
    (layer / "bad.py").write_text("import fastapi\nfrom sqlalchemy.orm import Session\n")
    (layer / "ok.py").write_text("import dataclasses\nfrom . import bad\n")
    monkeypatch.setitem(globals(), "SRC", tmp_path)
    found = forbidden_imports("domain", FORBIDDEN)
    assert len(found) == 2
