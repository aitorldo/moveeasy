"""Conocimiento del asistente (spec 07a §8): documentos y troceado, en Python puro.

El troceado es por encabezados y luego por tamaño (300-500 tokens, solape ~50). Los tokens se
estiman (4 caracteres por token aproximadamente): no hace falta el tokenizador del proveedor.
"""

import hashlib
import math
import re
from dataclasses import dataclass

from moveeasy.domain.exceptions import DomainError

DOCUMENT_ID = re.compile(r"[a-z0-9][a-z0-9-]{1,63}")
SUPPORTED_LANGUAGE = "es"
MIN_BODY_CHARS = 40

TARGET_TOKENS = 400
MAX_TOKENS = 500
OVERLAP_TOKENS = 50


class InvalidKnowledgeDocumentError(DomainError, ValueError):
    """Un documento incumple sus invariantes. El mensaje nombra el campo, nunca el contenido."""


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / 4)


@dataclass(frozen=True)
class KnowledgeDocument:
    document_id: str
    title: str
    source_ref: str
    license: str
    language: str
    topics: tuple[str, ...]
    body: str

    def __post_init__(self) -> None:
        if not DOCUMENT_ID.fullmatch(self.document_id):
            raise InvalidKnowledgeDocumentError(
                "id: debe ser un identificador estable en minúsculas"
            )
        for name in ("title", "source_ref", "license"):
            if not getattr(self, name).strip():
                raise InvalidKnowledgeDocumentError(f"{name}: no puede estar vacío")
        if self.language != SUPPORTED_LANGUAGE:
            raise InvalidKnowledgeDocumentError("language: solo se admite es")
        if not self.topics or any(not t.strip() for t in self.topics):
            raise InvalidKnowledgeDocumentError("topics: al menos un tema no vacío")
        if len(self.body.strip()) < MIN_BODY_CHARS:
            raise InvalidKnowledgeDocumentError("body: vacío o demasiado corto")

    @property
    def content_hash(self) -> str:
        """Hash del contenido y de los metadatos que se indexan. Si no cambia, no se re-embebe."""
        canonical = "\x1f".join(
            [self.document_id, self.title, self.source_ref, self.license, self.language]
            + list(self.topics)
            + [self.body.strip()]
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class DocumentChunk:
    index: int
    section: str
    text: str

    def embedding_text(self, title: str) -> str:
        """Lo que se embebe: el título y la sección dan contexto al fragmento."""
        heading = f"{title} — {self.section}" if self.section else title
        return f"{heading}\n{self.text}"


_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def _sections(body: str) -> list[tuple[str, str]]:
    """(ruta de encabezados, texto) por sección, en orden. El texto previo al primer encabezado
    pertenece a una sección sin nombre."""
    stack: list[tuple[int, str]] = []
    current_title = ""
    buffer: list[str] = []
    found: list[tuple[str, str]] = []

    def flush() -> None:
        text = "\n".join(buffer).strip()
        if text:
            found.append((current_title, text))
        buffer.clear()

    for line in body.strip().splitlines():
        match = _HEADING.match(line)
        if match:
            flush()
            level, title = len(match.group(1)), match.group(2)
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            current_title = " > ".join(t for _, t in stack)
        else:
            buffer.append(line)
    flush()
    return found


def _split_long_paragraph(paragraph: str, max_tokens: int) -> list[str]:
    """Un párrafo mayor que el máximo se divide por frases y, si hace falta, por palabras."""
    sentences = re.split(r"(?<=[.!?])\s+", paragraph)
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        parts = [sentence]
        if estimate_tokens(sentence) > max_tokens:  # frase gigante: por palabras
            words, parts, run = sentence.split(), [], ""
            for word in words:
                candidate = f"{run} {word}".strip()
                if estimate_tokens(candidate) > max_tokens and run:
                    parts.append(run)
                    run = word
                else:
                    run = candidate
            if run:
                parts.append(run)
        for part in parts:
            candidate = f"{current} {part}".strip()
            if estimate_tokens(candidate) > max_tokens and current:
                pieces.append(current)
                current = part
            else:
                current = candidate
    if current:
        pieces.append(current)
    return pieces


def _overlap_tail(text: str, overlap_tokens: int) -> str:
    """Las últimas palabras de `text` que suman unos `overlap_tokens` (empezando en una palabra)."""
    words = text.split()
    tail: list[str] = []
    for word in reversed(words):
        tail.insert(0, word)
        if estimate_tokens(" ".join(tail)) >= overlap_tokens:
            break
    return " ".join(tail)


def split_into_chunks(
    document: KnowledgeDocument,
    *,
    target_tokens: int = TARGET_TOKENS,
    max_tokens: int = MAX_TOKENS,
    overlap_tokens: int = OVERLAP_TOKENS,
) -> list[DocumentChunk]:
    """Troceado por encabezados y después por tamaño. Cada chunk (incluido su solape) cabe en
    `max_tokens`. Una sección corta es un único chunk; una larga se reparte en párrafos hasta
    `target_tokens` con solape entre chunks consecutivos de la misma sección."""
    if not 0 < overlap_tokens < target_tokens <= max_tokens:
        raise ValueError("límites de troceado incoherentes")
    chunks: list[DocumentChunk] = []
    for section, text in _sections(document.body):
        if estimate_tokens(text) <= max_tokens:
            chunks.append(DocumentChunk(len(chunks), section, text))
            continue
        paragraphs: list[str] = []
        for paragraph in re.split(r"\n\s*\n", text):
            paragraph = paragraph.strip()
            if not paragraph:
                continue
            if estimate_tokens(paragraph) > target_tokens:
                paragraphs.extend(_split_long_paragraph(paragraph, target_tokens))
            else:
                paragraphs.append(paragraph)
        current = ""
        previous_tail = ""
        for paragraph in paragraphs:
            candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
            if current and estimate_tokens(candidate) > target_tokens:
                chunks.append(DocumentChunk(len(chunks), section, current))
                previous_tail = _overlap_tail(current, overlap_tokens)
                joined = f"{previous_tail}\n\n{paragraph}".strip()
                current = joined if estimate_tokens(joined) <= max_tokens else paragraph
            else:
                current = candidate
        if current:
            chunks.append(DocumentChunk(len(chunks), section, current))
    return chunks
