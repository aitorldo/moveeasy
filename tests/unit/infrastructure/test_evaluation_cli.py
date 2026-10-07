"""CLI de evaluación (spec 07a §12.4): ensayo con el embedder fake, sin red ni BD."""

import pytest

from moveeasy.interfaces.cli import evaluate_assistant

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def dev_env(monkeypatch):
    for name in ("APP_ENV", "GEMINI_API_KEY", "DATABASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("APP_ENV", "dev")


def test_a_dry_run_with_the_fake_embedder_prints_the_sweep_and_the_recommendation(capsys):
    with pytest.raises(SystemExit) as stop:
        evaluate_assistant.main(["--fake"])
    out = capsys.readouterr().out
    assert stop.value.code == 0
    assert "FAKE (ensayo" in out and "umbral  embalaje  rechazos  equilibrado" in out
    assert "Recomendado: ASSISTANT_MIN_SIMILARITY=" in out
    assert "Ayuda de campos: 4/4" in out and "emb-01" in out


def test_without_the_dry_run_flag_it_refuses_the_fake_embedder(capsys):
    with pytest.raises(SystemExit) as stop:
        evaluate_assistant.main([])
    assert stop.value.code == 1 and "FAKE" in capsys.readouterr().err


def test_with_llm_needs_real_embeddings_and_a_key(capsys):
    with pytest.raises(SystemExit) as stop:
        evaluate_assistant.main(["--fake", "--with-llm"])
    assert stop.value.code == 1 and "GEMINI_API_KEY" in capsys.readouterr().err


def test_an_invalid_questions_file_fails_without_a_traceback(tmp_path, capsys):
    bad = tmp_path / "q.yaml"
    bad.write_text("version: 9\nquestions: []\n", encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        evaluate_assistant.main(["--fake", "--questions", str(bad)])
    assert stop.value.code == 1 and "preguntas no válidas" in capsys.readouterr().err
    with pytest.raises(SystemExit) as stop:
        evaluate_assistant.main(["--fake", "--questions", str(tmp_path / "no-existe.yaml")])
    assert stop.value.code == 1


def test_the_output_never_contains_secrets(capsys, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-clave-secreta-de-prueba")
    with pytest.raises(SystemExit):
        evaluate_assistant.main(["--fake"])
    captured = capsys.readouterr()
    assert "AIza-clave-secreta" not in captured.out + captured.err


def test_with_tools_also_needs_real_embeddings_and_a_key(capsys):
    with pytest.raises(SystemExit) as stop:
        evaluate_assistant.main(["--fake", "--with-tools"])
    assert stop.value.code == 1 and "GEMINI_API_KEY" in capsys.readouterr().err


def test_the_dry_run_ignores_the_tool_questions_in_the_retrieval_report(capsys):
    with pytest.raises(SystemExit):
        evaluate_assistant.main(["--fake"])
    out = capsys.readouterr().out
    assert "emb-01" in out and "fuera-01" in out and "inj-01" in out
    for tool_question in ("datos-01", "mixta-01", "sin-datos-01", "ajeno-01", "inyec-obj-01"):
        assert tool_question not in out  # no miden recuperación: no entran en la tabla
