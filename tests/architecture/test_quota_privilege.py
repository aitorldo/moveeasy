"""RN-8 (spec 03b): el privilegio de cuota se decide por `user_id`; en runtime NADA usa el email.

Y no hay endpoints HTTP de administración (A01). Comprobaciones estáticas sobre el AST.
"""

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "moveeasy"
# Código que decide cuota o privilegio en runtime (cada petición de análisis y /users/me)
RUNTIME_QUOTA_MODULES = ["application/quota.py"]
RUNTIME_QUOTA_FUNCTIONS = {
    "interfaces/api/dependencies.py": {"get_metered_vision_analyzer", "get_analysis_quota"},
}
EMAIL_MARKERS = ("email", "Email", "get_by_email")


def email_references(tree: ast.AST) -> list[str]:
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and any(m in node.id for m in EMAIL_MARKERS):
            found.append(node.id)
        elif isinstance(node, ast.Attribute) and any(m in node.attr for m in EMAIL_MARKERS):
            found.append(node.attr)
        elif isinstance(node, ast.arg) and any(m in node.arg for m in EMAIL_MARKERS):
            found.append(node.arg)
        elif isinstance(node, ast.alias) and any(m in node.name for m in EMAIL_MARKERS):
            found.append(node.name)
    return found


def functions_named(tree: ast.AST, names: set[str]) -> list[ast.AST]:
    return [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name in names
    ]


def test_privilege_never_resolved_by_email_at_runtime():
    for relative in RUNTIME_QUOTA_MODULES:
        tree = ast.parse((SRC / relative).read_text())
        assert email_references(tree) == [], relative
    for relative, names in RUNTIME_QUOTA_FUNCTIONS.items():
        tree = ast.parse((SRC / relative).read_text())
        functions = functions_named(tree, names)
        assert {f.name for f in functions} == names, (relative, "función no encontrada")  # type: ignore[attr-defined]
        for function in functions:
            assert email_references(function) == [], relative


def test_the_ports_that_hold_the_override_are_keyed_by_user_id():
    tree = ast.parse((SRC / "application/ports.py").read_text())
    methods = functions_named(tree, {"get_quota_override", "set_quota_override"})
    assert len(methods) == 2
    for method in methods:
        args = [a.arg for a in method.args.args if a.arg != "self"]  # type: ignore[attr-defined]
        assert args[0] == "user_id" and not any("email" in a for a in args)


def test_only_the_admin_command_resolves_an_email_and_writes_an_override():
    """El único módulo que junta `get_by_email` con `set_quota_override` es el caso de uso del
    comando de administración."""
    offenders = []
    for path in SRC.rglob("*.py"):
        text = path.read_text()
        tree = ast.parse(text)
        names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        if {"get_by_email", "set_quota_override"} <= names:
            offenders.append(str(path.relative_to(SRC)))
    assert offenders == ["application/set_quota_override.py"]


def test_no_http_layer_imports_the_admin_command_or_exposes_an_admin_route():
    for path in (SRC / "interfaces" / "api").rglob("*.py"):
        text = path.read_text()
        tree = ast.parse(text)
        for node in ast.walk(tree):
            module = ""
            if isinstance(node, ast.ImportFrom):
                module = node.module or ""
            elif isinstance(node, ast.Import):
                module = " ".join(a.name for a in node.names)
            assert "set_quota" not in module and "interfaces.cli" not in module, path.name
        assert "SetQuotaOverride" not in text and "set_quota_override" not in text, path.name
    routes = " ".join(
        p.read_text() for p in (SRC / "interfaces" / "api" / "routers").glob("*.py")
    ).lower()
    assert "/admin" not in routes and "override" not in routes


def test_the_detector_catches_an_email_based_decision(tmp_path):
    tree = ast.parse("async def f(users, email):\n    return await users.get_by_email(email)\n")
    assert set(email_references(tree)) >= {"email", "get_by_email"}
    assert email_references(ast.parse("async def f(users, user_id):\n    return user_id\n")) == []
