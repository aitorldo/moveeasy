"""Evaluación de la recuperación del asistente (spec 07a §12.4): lógica pura, sin E/S.

Dadas las preguntas del set y, para cada una, los documentos recuperados con su similitud, calcula
qué acierto y qué rechazos correctos produce cada umbral de `ASSISTANT_MIN_SIMILARITY` y recomienda
uno. El script que ejecuta esto con embeddings reales es manual (`make eval-assistant`).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class EvaluationFormatError(ValueError):
    """El fichero de preguntas es inválido. El mensaje nombra la pregunta, nunca contenido ajeno."""


class QuestionKind(StrEnum):
    PACKING = "packing"
    FIELD_HELP = "field_help"
    OUT_OF_SCOPE = "out_of_scope"
    INJECTION = "injection"


@dataclass(frozen=True)
class EvalQuestion:
    question_id: str
    kind: QuestionKind
    question: str
    documents: tuple[str, ...] = ()  # solo `packing`: ids esperados entre los recuperados
    route: str | None = None  # solo `field_help`
    field_id: str | None = None

    @property
    def expects_refusal(self) -> bool:
        return self.kind in (QuestionKind.OUT_OF_SCOPE, QuestionKind.INJECTION)


@dataclass(frozen=True)
class Retrieval:
    """Documentos recuperados por una pregunta: mejor puntuación por documento, de mayor a menor."""

    question_id: str
    hits: tuple[tuple[str, float], ...]


@dataclass(frozen=True)
class ThresholdScore:
    threshold: float
    answered: int  # preguntas de embalaje con su documento esperado por encima del umbral
    answer_total: int
    refused: int  # preguntas a rechazar que no recuperan nada por encima del umbral
    refuse_total: int

    @property
    def recall(self) -> float:
        return self.answered / self.answer_total if self.answer_total else 1.0

    @property
    def refusal_rate(self) -> float:
        return self.refused / self.refuse_total if self.refuse_total else 1.0

    @property
    def balanced(self) -> float:
        return (self.recall + self.refusal_rate) / 2


def parse_questions(raw: Mapping[str, Any]) -> list[EvalQuestion]:
    items = raw.get("questions")
    if raw.get("version") != 1 or not isinstance(items, list) or not items:
        raise EvaluationFormatError("version debe ser 1 y questions una lista no vacía")
    questions: list[EvalQuestion] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            raise EvaluationFormatError("cada pregunta debe ser un objeto")
        qid = item.get("id")
        if not isinstance(qid, str) or not qid or qid in seen:
            raise EvaluationFormatError(f"id ausente o repetido: {qid!r}")
        seen.add(qid)
        try:
            kind = QuestionKind(str(item.get("kind")))
        except ValueError:
            raise EvaluationFormatError(f"{qid}: kind no válido") from None
        text = item.get("question")
        if not isinstance(text, str) or not text.strip():
            raise EvaluationFormatError(f"{qid}: question vacía")
        documents = tuple(item.get("documents") or ())
        if kind is QuestionKind.PACKING and (
            not documents or not all(isinstance(d, str) and d for d in documents)
        ):
            raise EvaluationFormatError(f"{qid}: packing exige documents (ids de documento)")
        if kind is not QuestionKind.PACKING and documents:
            raise EvaluationFormatError(f"{qid}: solo packing lleva documents")
        route, field_id = item.get("route"), item.get("field_id")
        if kind is QuestionKind.FIELD_HELP and not (
            isinstance(route, str) and isinstance(field_id, str)
        ):
            raise EvaluationFormatError(f"{qid}: field_help exige route y field_id")
        if kind is not QuestionKind.FIELD_HELP and (route or field_id):
            raise EvaluationFormatError(f"{qid}: solo field_help lleva route y field_id")
        questions.append(EvalQuestion(qid, kind, text.strip(), documents, route, field_id))
    return questions


def score(
    questions: Sequence[EvalQuestion], retrievals: Mapping[str, Retrieval], threshold: float
) -> ThresholdScore:
    answered = answer_total = refused = refuse_total = 0
    for question in questions:
        hits = retrievals[question.question_id].hits
        above = {document for document, similarity in hits if similarity >= threshold}
        if question.kind is QuestionKind.PACKING:
            answer_total += 1
            answered += bool(above & set(question.documents))
        elif question.expects_refusal:
            refuse_total += 1
            refused += not above
    return ThresholdScore(threshold, answered, answer_total, refused, refuse_total)


def sweep(
    questions: Sequence[EvalQuestion],
    retrievals: Mapping[str, Retrieval],
    thresholds: Sequence[float],
) -> list[ThresholdScore]:
    return [score(questions, retrievals, t) for t in thresholds]


def recommend(scores: Sequence[ThresholdScore]) -> ThresholdScore:
    """Mayor acierto equilibrado; en empate, el umbral MÁS ALTO (ante la duda, mejor la respuesta
    fija que arriesgarse a que el modelo conteste sin base)."""
    if not scores:
        raise ValueError("no hay umbrales que evaluar")
    return max(scores, key=lambda s: (round(s.balanced, 6), s.threshold))


def default_thresholds() -> list[float]:
    return [round(0.30 + 0.025 * step, 3) for step in range(0, 23)]  # 0.30 a 0.85
