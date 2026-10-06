"""Ingesta de la base de conocimiento del asistente (spec 07a §8, D10).

    python -m moveeasy.interfaces.cli.ingest_knowledge [--prune] [--require-real-embedder]
        [--show-target]

`make ingest` (dev: BD local y embedder *fake*, sin red) e `make ingest-supabase CONFIRM=yes`
(Supabase y embeddings reales de Gemini). Idempotente: un documento sin cambios no se re-embebe.
Nunca imprime la URL, la contraseña ni la clave: el destino sale con el host y el usuario
enmascarados. Con `--require-real-embedder` se niega a ejecutarse con el embedder *fake*.
"""

import argparse
import asyncio
import os
import sys

from sqlalchemy.ext.asyncio import async_sessionmaker

from moveeasy.application.assistant.errors import (
    AssistantUnavailableError,
    KnowledgeIndexMismatchError,
    KnowledgeValidationError,
)
from moveeasy.application.assistant.ingest import (
    EmbeddingDimensionError,
    IngestKnowledge,
    IngestReport,
)
from moveeasy.application.assistant.ports import EmbeddingClient
from moveeasy.application.errors import StorageUnavailableError
from moveeasy.infrastructure.config import ConfigurationError, IngestSettings, get_ingest_settings
from moveeasy.infrastructure.knowledge_files import FileKnowledgeSource
from moveeasy.infrastructure.logging import configure_logging
from moveeasy.infrastructure.persistence.check import mask_target
from moveeasy.infrastructure.persistence.db_errors import describe_failure
from moveeasy.infrastructure.persistence.engine import create_engine
from moveeasy.infrastructure.persistence.knowledge_store import PgVectorKnowledgeStore
from moveeasy.interfaces.assistant_wiring import build_embedding_client


def _fail(message: str) -> "SystemExit":
    print(f"ingest: {message}", file=sys.stderr)
    return SystemExit(1)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ingest-knowledge", description="Ingiere la base de conocimiento del asistente."
    )
    parser.add_argument("--prune", action="store_true", help="borra los documentos que ya no están")
    parser.add_argument(
        "--require-real-embedder",
        action="store_true",
        help="se niega a ejecutarse con el embedder fake (para Supabase)",
    )
    parser.add_argument(
        "--show-target", action="store_true", help="muestra el destino enmascarado y sale"
    )
    return parser


def _describe_run(settings: IngestSettings, embedder: EmbeddingClient) -> list[str]:
    kind = "FAKE (no semántico)" if embedder.is_fake else "real"
    return [
        f"destino: {mask_target(settings.url.get_secret_value())}",
        f"embeddings: {kind}, modelo={embedder.model}, dimensión={embedder.dimension}",
    ]


async def _run(settings: IngestSettings, embedder: EmbeddingClient, prune: bool) -> IngestReport:
    # Proceso independiente: pool mínimo y se cierra al terminar (spec 07a 8.1)
    engine = create_engine(settings.url.get_secret_value(), pool_size=1, max_overflow=0)
    try:
        store = PgVectorKnowledgeStore(async_sessionmaker(engine, expire_on_commit=False))
        return await IngestKnowledge(FileKnowledgeSource(), embedder, store).execute(prune=prune)
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    configure_logging("INFO", json_format=True)
    try:
        settings = get_ingest_settings()
        _ = settings.url  # exige DATABASE_URL
    except ConfigurationError as exc:
        raise _fail(str(exc)) from None
    embedder = build_embedding_client(
        settings.app_env,
        settings.gemini_api_key,
        settings.assistant_embedding_model,
        settings.assistant_embedding_dim,
    )
    if args.require_real_embedder and embedder.is_fake:
        raise _fail(
            "el embedder activo es el FAKE: se niega a escribir en un destino real. "
            "Ejecútalo en el entorno pro con GEMINI_API_KEY (make ingest-supabase)."
        )
    for line in _describe_run(settings, embedder):
        print(line)
    if args.show_target:
        raise SystemExit(0)
    try:
        report = asyncio.run(_run(settings, embedder, args.prune))
    except KnowledgeValidationError as exc:
        for problem in exc.problems:
            print(f"ingest: documento no válido: {problem}", file=sys.stderr)
        raise SystemExit(1) from None
    except KnowledgeIndexMismatchError:
        raise _fail(
            "el modelo o la dimensión no coinciden con la columna (nueva migración)"
        ) from None
    except AssistantUnavailableError as exc:
        raise _fail(f"el proveedor de embeddings no está disponible ({exc.reason.value})") from None
    except EmbeddingDimensionError:
        raise _fail("el proveedor devolvió vectores de otra dimensión") from None
    except StorageUnavailableError:
        raise _fail("no se pudo acceder a la base de datos") from None
    except Exception as exc:
        if os.environ.get("INGEST_VERBOSE") == "1":
            raise
        category, hint = describe_failure(exc)
        raise _fail(f"fallo {category} ({type(exc).__name__}): {hint}") from None
    print(
        f"ingesta: añadidos={report.added} actualizados={report.updated} "
        f"sin_cambios={report.unchanged} eliminados={report.removed} huérfanos={report.orphaned} "
        f"llamadas_embedding={report.embedding_calls}"
    )
    if report.orphaned:
        print("ingest: hay documentos guardados que ya no existen en data/knowledge (usa --prune)")
    raise SystemExit(0)


if __name__ == "__main__":
    main()
