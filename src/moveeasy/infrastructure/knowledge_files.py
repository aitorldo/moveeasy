"""Fuente de conocimiento: ficheros `.md` con *front-matter* (spec 07a §8).

Subconjunto ESTRICTO de YAML, sin dependencia nueva: líneas `clave: valor` (valor entre comillas
opcionales) y `topics: [a, b, c]`. Cualquier otra cosa es un error. Se validan todos los ficheros
y se devuelven TODOS los problemas juntos (rutas e ids, nunca contenido): la ingesta aborta sin
cambios.
"""

from pathlib import Path

from moveeasy.application.assistant.errors import KnowledgeValidationError
from moveeasy.application.assistant.ports import KnowledgeSource
from moveeasy.domain.knowledge import InvalidKnowledgeDocumentError, KnowledgeDocument

DEFAULT_KNOWLEDGE_DIR = Path(__file__).resolve().parents[3] / "data" / "knowledge"
MAX_FILE_BYTES = 100 * 1024
REQUIRED_KEYS = ("id", "title", "source_ref", "license", "language", "topics")


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _parse_front_matter(text: str) -> tuple[dict[str, str | list[str]], str]:
    """(metadatos, cuerpo). `ValueError` con un mensaje que no incluye contenido."""
    lines = text.lstrip("﻿").splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("front-matter ausente (debe empezar por ---)")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise ValueError("front-matter sin cerrar (falta el segundo ---)") from None
    meta: dict[str, str | list[str]] = {}
    for number, line in enumerate(lines[1:end], start=2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, value = line.partition(":")
        key = key.strip()
        if not separator or not key.replace("_", "").isalnum() or key != key.lower():
            raise ValueError(f"línea {number}: se esperaba «clave: valor»")
        if key not in REQUIRED_KEYS:
            raise ValueError(f"línea {number}: clave no admitida «{key}»")
        if key in meta:
            raise ValueError(f"línea {number}: clave repetida «{key}»")
        value = value.strip()
        if key == "topics":
            if not (value.startswith("[") and value.endswith("]")):
                raise ValueError(f"línea {number}: topics debe ser una lista [a, b]")
            meta[key] = [_unquote(t) for t in value[1:-1].split(",") if t.strip()]
        else:
            meta[key] = _unquote(value)
    return meta, "\n".join(lines[end + 1 :]).strip()


class FileKnowledgeSource(KnowledgeSource):
    def __init__(self, directory: Path = DEFAULT_KNOWLEDGE_DIR) -> None:
        self._directory = directory

    def load_all(self) -> list[KnowledgeDocument]:
        files = sorted(
            p for p in self._directory.glob("*.md") if p.is_file() and not p.name.startswith(".")
        )
        problems: list[str] = []
        documents: list[KnowledgeDocument] = []
        seen: dict[str, str] = {}
        if not files:
            raise KnowledgeValidationError(
                ["no hay documentos .md en el directorio de conocimiento"]
            )
        for path in files:
            document = self._load_one(path, problems)
            if document is None:
                continue
            if document.document_id in seen:
                problems.append(
                    f"{path.name}: id repetido «{document.document_id}» "
                    f"({seen[document.document_id]})"
                )
                continue
            seen[document.document_id] = path.name
            documents.append(document)
        if problems:
            raise KnowledgeValidationError(problems)
        return documents

    @staticmethod
    def _load_one(path: Path, problems: list[str]) -> KnowledgeDocument | None:
        if path.stat().st_size == 0:
            problems.append(f"{path.name}: fichero vacío")
            return None
        if path.stat().st_size > MAX_FILE_BYTES:
            problems.append(f"{path.name}: supera {MAX_FILE_BYTES // 1024} KB")
            return None
        try:
            meta, body = _parse_front_matter(path.read_text("utf-8"))
        except UnicodeDecodeError:
            problems.append(f"{path.name}: no es UTF-8")
            return None
        except ValueError as exc:
            problems.append(f"{path.name}: {exc}")
            return None
        missing = [k for k in REQUIRED_KEYS if not meta.get(k)]
        if missing:
            problems.append(f"{path.name}: falta {', '.join(missing)}")
            return None
        topics = meta["topics"]
        try:
            return KnowledgeDocument(
                document_id=str(meta["id"]),
                title=str(meta["title"]),
                source_ref=str(meta["source_ref"]),
                license=str(meta["license"]),
                language=str(meta["language"]),
                topics=tuple(topics) if isinstance(topics, list) else (str(topics),),
                body=body,
            )
        except InvalidKnowledgeDocumentError as exc:
            problems.append(f"{path.name}: {exc}")
            return None
