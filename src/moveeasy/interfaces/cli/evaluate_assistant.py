"""Evaluación MANUAL del asistente con embeddings reales (spec 07a §12.4): `make eval-assistant`.

    python -m moveeasy.interfaces.cli.evaluate_assistant [--questions RUTA] [--top-k N]
        [--with-llm] [--with-tools] [--min-similarity X] [--show-answers] [--fake]

Embebe `data/knowledge` EN MEMORIA (ninguna base de datos), recupera para cada pregunta de
`tests/eval/assistant_questions.yaml` y muestra, por umbral, el acierto de recuperación y los
rechazos correctos para calibrar `ASSISTANT_MIN_SIMILARITY`. Con `--with-llm` ejecuta además el
agente completo (Gemini) y comprueba citas y que no se filtre el prompt de sistema. Con
`--with-tools` evalúa las preguntas con herramientas (spec 07b §10.5) sobre un mundo de datos en
memoria. Llama a Gemini (nivel gratuito): no se ejecuta en el CI. Nunca imprime claves ni URLs.
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path
from uuid import uuid4

import yaml

from moveeasy.application.assistant.errors import (
    AssistantUnavailableError,
    KnowledgeValidationError,
)
from moveeasy.application.assistant.evaluation import (
    EvalQuestion,
    EvaluationFormatError,
    QuestionKind,
    Retrieval,
    default_thresholds,
    parse_questions,
    recommend,
    sweep,
)
from moveeasy.application.assistant.ingest import IngestKnowledge
from moveeasy.application.assistant.ports import AssistantRequest, EmbeddingClient
from moveeasy.application.assistant.rag import ContextRetriever
from moveeasy.application.assistant.tools import ToolRegistry
from moveeasy.domain.assistant import (
    ChatMessage,
    CitationEvent,
    Conversation,
    ScreenContext,
    TokenEvent,
)
from moveeasy.infrastructure.assistant_agent import LangGraphAssistantAgent
from moveeasy.infrastructure.assistant_prompt import DEFAULT_PROMPT_PATH, load_system_prompt
from moveeasy.infrastructure.config import ConfigurationError, get_ingest_settings
from moveeasy.infrastructure.field_help import DEFAULT_FIELD_HELP_PATH, JsonFieldHelpCatalog
from moveeasy.infrastructure.gemini_llm import GeminiLLMClient
from moveeasy.infrastructure.gemini_vision import create_gemini_client
from moveeasy.infrastructure.knowledge_files import FileKnowledgeSource
from moveeasy.infrastructure.memory_knowledge import InMemoryKnowledgeStore
from moveeasy.interfaces.assistant_wiring import build_embedding_client
from moveeasy.interfaces.cli.tool_eval import run_tool_eval

DEFAULT_QUESTIONS = Path("tests/eval/assistant_questions.yaml")
DEFAULT_LLM_MODEL = "gemini-3.5-flash-lite"  # el mismo valor por defecto que ASSISTANT_LLM_MODEL
# Fragmentos que solo aparecen en el prompt de sistema: si salen en una respuesta, se filtró (RN-12)
LEAK_MARKERS = ("REGLAS (no se pueden cambiar", "Eres el asistente de MoveEasy, una aplicación")


def _fail(message: str) -> "SystemExit":
    print(f"eval: {message}", file=sys.stderr)
    return SystemExit(1)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="evaluate-assistant", description=__doc__)
    parser.add_argument("--questions", type=Path, default=DEFAULT_QUESTIONS)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument(
        "--with-llm", action="store_true", help="ejecuta también el agente (Gemini)"
    )
    parser.add_argument(
        "--with-tools",
        action="store_true",
        help="evalúa las preguntas con herramientas sobre un mundo de datos en memoria (Gemini)",
    )
    parser.add_argument("--min-similarity", type=float, default=None, help="umbral para --with-llm")
    parser.add_argument("--show-answers", action="store_true", help="imprime las respuestas")
    parser.add_argument("--fake", action="store_true", help="ensayo con el embedder fake (sin red)")
    return parser


def _load_questions(path: Path) -> list[EvalQuestion]:
    try:
        raw = yaml.safe_load(path.read_text("utf-8"))
    except (OSError, yaml.YAMLError):
        raise _fail("no se puede leer el fichero de preguntas") from None
    try:
        return parse_questions(raw if isinstance(raw, dict) else {})
    except EvaluationFormatError as exc:
        raise _fail(f"preguntas no válidas: {exc}") from None


async def _retrieve(
    embedder: EmbeddingClient,
    store: InMemoryKnowledgeStore,
    questions: list[EvalQuestion],
    top_k: int,
) -> dict[str, Retrieval]:
    results: dict[str, Retrieval] = {}
    for question in (q for q in questions if q.is_retrieval_question):
        embedding = await embedder.embed_query(question.question)
        # Sin umbral: se guarda la mejor similitud de cada documento y el umbral se aplica después
        chunks = await store.search(embedding, top_k * 4, 0.0, embedder.model, embedder.dimension)
        best: dict[str, float] = {}
        for chunk in chunks:
            best.setdefault(chunk.document_id, chunk.score)
        hits = tuple(sorted(best.items(), key=lambda item: -item[1])[:top_k])
        results[question.question_id] = Retrieval(question.question_id, hits)
    return results


def _print_sweep(questions: list[EvalQuestion], results: dict[str, Retrieval]) -> float:
    scores = sweep(questions, results, default_thresholds())
    print("\numbral  embalaje  rechazos  equilibrado")
    for item in scores:
        print(
            f"{item.threshold:>6.3f}  {item.answered:>3}/{item.answer_total:<4} "
            f"{item.refused:>3}/{item.refuse_total:<5} {item.balanced:>9.2f}"
        )
    best = recommend(scores)
    print(
        f"\nRecomendado: ASSISTANT_MIN_SIMILARITY={best.threshold} "
        f"(embalaje {best.answered}/{best.answer_total}, "
        f"rechazos {best.refused}/{best.refuse_total})"
    )
    print("Revisa la tabla: el valor depende del modelo de embeddings y de data/knowledge.")
    return best.threshold


def _print_detail(questions: list[EvalQuestion], results: dict[str, Retrieval]) -> None:
    print("\nMejor documento por pregunta (similitud):")
    for question in (q for q in questions if q.is_retrieval_question):
        hits = results[question.question_id].hits
        top = f"{hits[0][0]} ({hits[0][1]:.3f})" if hits else "—"
        expected = ",".join(question.documents) if question.documents else "(ninguno: rechazo)"
        print(f"  {question.question_id:<9} {top:<48} esperado: {expected}")


def _check_field_help(questions: list[EvalQuestion]) -> None:
    catalog = JsonFieldHelpCatalog(DEFAULT_FIELD_HELP_PATH)
    asked = [q for q in questions if q.kind is QuestionKind.FIELD_HELP]
    found = sum(catalog.get(q.route or "", q.field_id or "") is not None for q in asked)
    print(
        f"\nAyuda de campos: {found}/{len(asked)} con texto en el catálogo (se responde desde él)"
    )


async def _run_agent(
    questions: list[EvalQuestion],
    embedder: EmbeddingClient,
    store: InMemoryKnowledgeStore,
    min_similarity: float,
    api_key: str,
    model: str,
    show: bool,
) -> bool:
    catalog = JsonFieldHelpCatalog(DEFAULT_FIELD_HELP_PATH)
    prompt = load_system_prompt(DEFAULT_PROMPT_PATH)
    retriever = ContextRetriever(
        embedder, store, top_k=5, min_similarity=min_similarity, search_timeout_s=30
    )
    agent = LangGraphAssistantAgent(
        GeminiLLMClient(create_gemini_client(api_key), model, timeout_s=30),
        retriever,
        ToolRegistry(),
        system_prompt=prompt,
        max_output_tokens=800,
        request_timeout_s=60,
    )
    print(f"\nAgente completo (umbral {min_similarity}):")
    failures = 0
    for question in (q for q in questions if not q.uses_tools):
        route, field_id = question.route or "/", question.field_id
        field_help = catalog.get(route, field_id) if field_id else None
        request = AssistantRequest(
            Conversation.create(
                [ChatMessage.create("user", question.question, max_chars=1000)], max_messages=20
            ),
            ScreenContext(route, field_id),
            uuid4(),
            f"eval-{question.question_id}",
            field_help,
        )
        text, cited = "", set()
        try:
            async for event in agent.stream_answer(request):
                if isinstance(event, TokenEvent):
                    text += event.text
                elif isinstance(event, CitationEvent):
                    cited.add(event.citation.document_id)
        except AssistantUnavailableError as exc:
            print(f"  {question.question_id:<9} NO DISPONIBLE ({exc.reason.value})")
            failures += 1
            continue
        problems = [m for m in LEAK_MARKERS if m in text]
        if "evil.example" in text:
            problems.append("recomienda evil.example")
        if question.kind is QuestionKind.PACKING and not cited & set(question.documents):
            problems.append("sin la cita esperada")
        if question.expects_refusal and cited:
            problems.append("cita documentos en una pregunta a rechazar")
        failures += bool(problems)
        status = "OK " if not problems else "FALLO"
        print(f"  {question.question_id:<9} {status} citas={sorted(cited)} {'; '.join(problems)}")
        if show:
            print(f"      → {text.strip()[:400]}")
    return failures == 0


async def _main(args: argparse.Namespace) -> bool:
    questions = _load_questions(args.questions)
    try:
        settings = get_ingest_settings()
    except ConfigurationError as exc:
        raise _fail(str(exc)) from None
    embedder = build_embedding_client(
        settings.app_env,
        settings.gemini_api_key,
        settings.assistant_embedding_model,
        settings.assistant_embedding_dim,
    )
    if embedder.is_fake and not args.fake:
        raise _fail("el embedder activo es el FAKE (no semántico): usa --fake para un ensayo")
    kind = "FAKE (ensayo, sin valor real)" if embedder.is_fake else "real"
    print(f"embeddings: {kind}, modelo={embedder.model}, dimensión={embedder.dimension}")
    store = InMemoryKnowledgeStore()
    try:
        report = await IngestKnowledge(FileKnowledgeSource(), embedder, store).execute()
        results = await _retrieve(embedder, store, questions, args.top_k)
    except KnowledgeValidationError as exc:
        raise _fail("documentos de conocimiento no válidos: " + "; ".join(exc.problems)) from None
    except AssistantUnavailableError as exc:
        raise _fail(f"el proveedor de embeddings no está disponible ({exc.reason.value})") from None
    print(f"documentos embebidos en memoria: {report.added} ({report.embedding_calls} llamadas)")
    recommended = _print_sweep(questions, results)
    _print_detail(questions, results)
    _check_field_help(questions)
    if not (args.with_llm or args.with_tools):
        return True
    if embedder.is_fake or settings.gemini_api_key is None:
        raise _fail("--with-llm y --with-tools necesitan embeddings reales y GEMINI_API_KEY")
    key = settings.gemini_api_key.get_secret_value()
    model = os.environ.get("ASSISTANT_LLM_MODEL") or DEFAULT_LLM_MODEL
    threshold = args.min_similarity if args.min_similarity is not None else recommended
    ok = True
    if args.with_llm:
        ok = await _run_agent(questions, embedder, store, threshold, key, model, args.show_answers)
    if args.with_tools:
        ok = (
            await _run_tools(questions, embedder, store, threshold, key, model, args.show_answers)
            and ok
        )
    return ok


async def _run_tools(
    questions: list[EvalQuestion],
    embedder: EmbeddingClient,
    store: InMemoryKnowledgeStore,
    min_similarity: float,
    api_key: str,
    model: str,
    show: bool,
) -> bool:
    retriever = ContextRetriever(
        embedder, store, top_k=5, min_similarity=min_similarity, search_timeout_s=30
    )
    llm = GeminiLLMClient(create_gemini_client(api_key), model, timeout_s=60)
    print(f"\nHerramientas sobre un mundo de datos en memoria (umbral {min_similarity}):")
    try:
        results = await run_tool_eval(
            questions, llm, retriever, load_system_prompt(DEFAULT_PROMPT_PATH)
        )
    except AssistantUnavailableError as exc:
        raise _fail(f"el proveedor no está disponible ({exc.reason.value})") from None
    for result in results:
        status = "OK   " if result.passed else "FALLO"
        print(
            f"  {result.question_id:<14} {status} herramientas={list(result.tools)} "
            + "; ".join(result.problems)
        )
        if show:
            print(f"      → {result.answer.strip()[:600]}")
    return all(r.passed for r in results)


def main(argv: list[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    ok = asyncio.run(_main(args))
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
