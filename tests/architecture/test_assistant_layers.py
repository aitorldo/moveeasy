"""Reglas de capas del asistente (spec 07a §3.2 y AC-12/AC-13): comprobaciones estáticas (AST).

import-linter ya impide que `domain` y `application` importen frameworks o infraestructura; estas
pruebas añaden las reglas propias del asistente y fallan con un mensaje que dice qué se rompió.
"""

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "moveeasy"
APPLICATION = SRC / "application" / "assistant"
DOMAIN_FILES = [SRC / "domain" / "assistant.py", SRC / "domain" / "knowledge.py"]
# Prohibido en domain y application: orquestación, SDKs, BD, web, vector store y red
FORBIDDEN = {
    "langgraph",
    "langchain",
    "langchain_core",
    "google",
    "sqlalchemy",
    "asyncpg",
    "pgvector",
    "fastapi",
    "starlette",
    "pydantic",
    "httpx",
    "yaml",
}


def imported_modules(path: Path) -> list[str]:
    modules: list[str] = []
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.Import):
            modules += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            modules.append(node.module or "")
    return modules


def assistant_application_files() -> list[Path]:
    return sorted(APPLICATION.rglob("*.py"))


def test_there_are_assistant_modules_to_check():
    assert len(assistant_application_files()) >= 8 and all(p.exists() for p in DOMAIN_FILES)


def test_domain_and_application_of_the_assistant_import_no_framework_or_provider():
    offenders = [
        f"{path.relative_to(SRC)}: {module}"
        for path in [*assistant_application_files(), *DOMAIN_FILES]
        for module in imported_modules(path)
        if module.split(".")[0] in FORBIDDEN
    ]
    assert offenders == [], "domain y application del asistente no pueden importar: " + str(
        offenders
    )


def test_assistant_application_never_imports_infrastructure_or_interfaces():
    offenders = [
        f"{path.relative_to(SRC)}: {module}"
        for path in [*assistant_application_files(), *DOMAIN_FILES]
        for module in imported_modules(path)
        if module.startswith(("moveeasy.infrastructure", "moveeasy.interfaces"))
    ]
    assert offenders == []


def test_domain_assistant_does_not_import_application():
    offenders = [
        f"{path.name}: {module}"
        for path in DOMAIN_FILES
        for module in imported_modules(path)
        if module.startswith("moveeasy.application")
    ]
    assert offenders == []


def test_ask_assistant_knows_only_the_registry_not_concrete_tools():
    """AC-12: registrar herramientas no obliga a tocar `AskAssistant` ni los puertos."""
    text = (APPLICATION / "ask_assistant.py").read_text("utf-8")
    imports = imported_modules(APPLICATION / "ask_assistant.py")
    assert "moveeasy.application.assistant.tools" in imports  # solo el registro
    assert not any(m.startswith("moveeasy.application.assistant.tools.") for m in imports)
    for forbidden_name in ("list_rooms", "get_room_objects", "list_boxes", "explain_box_estimate"):
        assert forbidden_name not in text


def test_the_tool_input_schemas_declared_in_application_never_carry_a_user_id():
    """07b-D2: la identidad la aporta siempre el servidor (`ToolContext`)."""
    for path in assistant_application_files():
        text = path.read_text("utf-8")
        if path.name in {"tools.py", "ports.py"}:
            continue
        assert '"user_id"' not in text or path.name == "ask_assistant.py", path.name
