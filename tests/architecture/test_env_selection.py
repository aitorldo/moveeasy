"""RN-2/RN-3 de la spec de despliegue: el entorno solo se lee donde toca."""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "moveeasy"
# Único código que puede ramificar por entorno: la config, el composition root (y su cableado del
# asistente, compartido con los comandos) y main.py (que decide /docs y CORS al construir la app).
ALLOWED = {
    "infrastructure/config/settings.py",
    "interfaces/api/composition.py",
    "interfaces/assistant_wiring.py",
    "main.py",
}
BRANCHING_ON_ENV = re.compile(r"\bapp_env\s*(==|!=|in\b|not in\b)|\bAPP_ENV\b")


def python_files():
    return [p for p in SRC.rglob("*.py")]


def test_no_branching_on_the_environment_outside_config_composition_and_main():
    offenders = []
    for path in python_files():
        relative = path.relative_to(SRC).as_posix()
        if relative in ALLOWED:
            continue
        if BRANCHING_ON_ENV.search(path.read_text("utf-8")):
            offenders.append(relative)
    assert offenders == []


def test_domain_and_application_do_not_know_the_environment():
    for layer in ("domain", "application"):
        for path in (SRC / layer).rglob("*.py"):
            text = path.read_text("utf-8")
            assert "app_env" not in text and "APP_ENV" not in text, path


def test_fake_adapters_are_only_instantiated_in_the_composition_root():
    pattern = re.compile(r"\bFake\w+\(")
    offenders = []
    for path in python_files():
        relative = path.relative_to(SRC).as_posix()
        if relative in {"interfaces/api/composition.py", "interfaces/assistant_wiring.py"}:
            continue
        for line in path.read_text("utf-8").splitlines():
            if pattern.search(line) and not line.lstrip().startswith(("class ", "#", '"""')):
                offenders.append(f"{relative}: {line.strip()}")
    assert offenders == []


def test_the_real_vision_adapter_is_only_built_in_the_composition_root():
    for path in python_files():
        relative = path.relative_to(SRC).as_posix()
        if relative in {"interfaces/api/composition.py", "infrastructure/gemini_vision.py"}:
            continue
        assert "GeminiVisionAnalyzer(" not in path.read_text("utf-8"), relative
