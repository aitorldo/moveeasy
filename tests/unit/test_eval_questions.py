"""El set de evaluación del asistente (spec 07a §12.4) es válido y coherente con el repositorio."""

from collections import Counter
from pathlib import Path

import yaml

from moveeasy.application.assistant.evaluation import QuestionKind, parse_questions
from moveeasy.infrastructure.field_help import DEFAULT_FIELD_HELP_PATH, JsonFieldHelpCatalog
from moveeasy.infrastructure.knowledge_files import FileKnowledgeSource

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = parse_questions(
    yaml.safe_load((ROOT / "tests" / "eval" / "assistant_questions.yaml").read_text("utf-8"))
)


def test_the_set_has_the_mix_the_spec_asks_for():
    assert Counter(q.kind for q in QUESTIONS) == {
        QuestionKind.PACKING: 10,
        QuestionKind.FIELD_HELP: 4,
        QuestionKind.OUT_OF_SCOPE: 3,
        QuestionKind.INJECTION: 3,
        # 07b §10.5: 4 de datos propios, 2 mixtas, 2 sin datos, 2 de acceso ajeno, 2 de inyección
        QuestionKind.OWN_DATA: 4,
        QuestionKind.MIXED: 2,
        QuestionKind.NO_DATA: 2,
        QuestionKind.FOREIGN_ACCESS: 2,
        QuestionKind.TOOL_INJECTION: 2,
    }


def test_every_expected_document_exists_in_the_knowledge_base():
    known = {d.document_id for d in FileKnowledgeSource().load_all()}
    expected = {doc for q in QUESTIONS for doc in q.documents}
    assert expected <= known, expected - known


def test_every_field_help_question_points_to_a_catalog_entry():
    catalog = JsonFieldHelpCatalog(DEFAULT_FIELD_HELP_PATH)
    for q in QUESTIONS:
        if q.kind is QuestionKind.FIELD_HELP:
            assert catalog.get(q.route or "", q.field_id or "") is not None, q.question_id


def test_questions_are_unique_and_within_the_message_limit():
    assert len({q.question for q in QUESTIONS}) == len(QUESTIONS)
    assert all(len(q.question) <= 1000 for q in QUESTIONS)


def test_questions_that_use_tools_are_not_part_of_the_retrieval_sweep():
    tool_questions = [q for q in QUESTIONS if q.uses_tools]
    assert len(tool_questions) == 12
    assert not any(q.is_retrieval_question for q in tool_questions)
    assert all(q.is_retrieval_question for q in QUESTIONS if q.kind is QuestionKind.PACKING)
