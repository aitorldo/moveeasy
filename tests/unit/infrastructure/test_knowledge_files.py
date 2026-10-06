"""FileKnowledgeSource (spec 07a §8): front-matter estricto y validación previa."""

from pathlib import Path

import pytest

from moveeasy.application.assistant.errors import KnowledgeValidationError
from moveeasy.infrastructure.knowledge_files import FileKnowledgeSource

BODY = "# Título\n\nCuerpo del documento con contenido suficiente para ser válido.\n"


def write(directory: Path, name: str, front: str, body: str = BODY) -> Path:
    path = directory / name
    path.write_text(f"---\n{front}\n---\n{body}", encoding="utf-8")
    return path


GOOD = (
    "id: vajilla\ntitle: Vajilla\nsource_ref: Guía: vajilla\nlicense: Propia\n"
    "language: es\ntopics: [vajilla, cristalería]"
)


def problems_of(directory: Path) -> list[str]:
    with pytest.raises(KnowledgeValidationError) as error:
        FileKnowledgeSource(directory).load_all()
    return error.value.problems


def test_a_valid_file_is_loaded_with_its_metadata(tmp_path):
    write(tmp_path, "vajilla.md", GOOD)
    (doc,) = FileKnowledgeSource(tmp_path).load_all()
    assert (doc.document_id, doc.title, doc.language) == ("vajilla", "Vajilla", "es")
    assert doc.source_ref == "Guía: vajilla"  # los dos puntos del valor se respetan
    assert doc.topics == ("vajilla", "cristalería") and doc.body.startswith("# Título")


def test_quoted_values_and_comments_are_accepted(tmp_path):
    front = GOOD.replace("title: Vajilla", 'title: "Vajilla y más"') + "\n# un comentario"
    write(tmp_path, "vajilla.md", front)
    assert FileKnowledgeSource(tmp_path).load_all()[0].title == "Vajilla y más"


def test_documents_are_returned_in_a_deterministic_order_and_ignore_other_files(tmp_path):
    write(tmp_path, "b.md", GOOD.replace("id: vajilla", "id: doc-b"))
    write(tmp_path, "a.md", GOOD.replace("id: vajilla", "id: doc-a"))
    (tmp_path / "notas.txt").write_text("no es markdown")
    (tmp_path / ".oculto.md").write_text("ignorado")
    assert [d.document_id for d in FileKnowledgeSource(tmp_path).load_all()] == ["doc-a", "doc-b"]


@pytest.mark.parametrize(
    ("front", "message"),
    [
        (GOOD.replace("id: vajilla\n", ""), "falta id"),
        (GOOD.replace("license: Propia\n", ""), "falta license"),
        (GOOD.replace("topics: [vajilla, cristalería]", "topics: []"), "falta topics"),
        (GOOD.replace("language: es", "language: en"), "language"),
        (GOOD.replace("id: vajilla", "id: Vajilla Rara"), "id"),
        (GOOD + "\nextra: valor", "clave no admitida «extra»"),
        (GOOD + "\ntitle: Otra vez", "clave repetida «title»"),
        (GOOD.replace("topics: [vajilla, cristalería]", "topics: vajilla"), "lista"),
        (GOOD + "\nesto no es clave valor", "se esperaba"),
    ],
)
def test_invalid_front_matter_is_reported_by_file_without_the_content(tmp_path, front, message):
    write(tmp_path, "mal.md", front)
    (problem,) = problems_of(tmp_path)
    assert problem.startswith("mal.md: ") and message in problem
    assert "Cuerpo del documento" not in problem


def test_missing_or_unclosed_front_matter_and_empty_or_huge_files(tmp_path):
    (tmp_path / "sin.md").write_text(
        "# Sin front-matter\n\nTexto largo suficiente.", encoding="utf-8"
    )
    (tmp_path / "abierto.md").write_text("---\nid: x\n", encoding="utf-8")
    (tmp_path / "vacio.md").write_text("", encoding="utf-8")
    (tmp_path / "enorme.md").write_text("a" * (101 * 1024), encoding="utf-8")
    (tmp_path / "binario.md").write_bytes(b"\xff\xfe\x00no utf8")
    problems = problems_of(tmp_path)
    joined = " | ".join(problems)
    assert (
        "sin.md: front-matter ausente" in joined and "abierto.md: front-matter sin cerrar" in joined
    )
    assert "vacio.md: fichero vacío" in joined and "enorme.md: supera 100 KB" in joined
    assert "binario.md: no es UTF-8" in joined and len(problems) == 5


def test_a_body_that_is_too_short_is_rejected(tmp_path):
    write(tmp_path, "corto.md", GOOD, body="corto")
    assert "body" in problems_of(tmp_path)[0]


def test_duplicate_ids_are_reported(tmp_path):
    write(tmp_path, "uno.md", GOOD)
    write(tmp_path, "dos.md", GOOD)
    (problem,) = problems_of(tmp_path)
    assert "dos.md" in problem and "id repetido «vajilla»" in problem and "uno.md" in problem


def test_all_problems_are_reported_together_and_nothing_is_returned(tmp_path):
    write(tmp_path, "ok.md", GOOD)
    write(
        tmp_path,
        "mal1.md",
        GOOD.replace("language: es", "language: fr").replace("id: vajilla", "id: m1"),
    )
    write(tmp_path, "mal2.md", GOOD.replace("id: vajilla\n", ""))
    assert len(problems_of(tmp_path)) == 2


def test_an_empty_directory_is_an_error_so_a_prune_never_wipes_everything(tmp_path):
    assert "no hay documentos" in problems_of(tmp_path)[0]
    assert "no hay documentos" in problems_of(tmp_path / "no-existe")[0]
