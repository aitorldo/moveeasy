"""Prompt de sistema del asistente (spec 07a RN-10 a RN-16), versionado en `data/assistant/`.

Es contenido de producto, revisable en un PR; no se construye con datos del usuario.
"""

import hashlib
from pathlib import Path

DEFAULT_PROMPT_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "assistant" / "system_prompt.md"
)
MAX_PROMPT_CHARS = 4000


class SystemPromptError(Exception):
    """El prompt no se puede leer o es inválido. El mensaje no incluye la ruta absoluta."""


def load_system_prompt(path: Path = DEFAULT_PROMPT_PATH) -> str:
    try:
        text = path.read_text("utf-8").strip()
    except (OSError, UnicodeDecodeError) as exc:
        raise SystemPromptError(
            f"no se puede leer el prompt de sistema ({type(exc).__name__})"
        ) from None
    if not text or len(text) > MAX_PROMPT_CHARS:
        raise SystemPromptError(
            f"el prompt de sistema debe tener entre 1 y {MAX_PROMPT_CHARS} caracteres"
        )
    return text


def prompt_fingerprint(text: str) -> str:
    """Huella corta para el log (qué versión del prompt respondió), sin el texto."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
