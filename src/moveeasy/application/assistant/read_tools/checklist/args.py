"""Validación estricta de los argumentos del LLM para las herramientas del checklist (spec 07c §5).

Esquema cerrado (`additionalProperties: false`) y SIN `user_id` ni `move_id` (D2, D10). Un argumento
inválido devuelve un `ToolFailure` controlado que nombra el argumento y los valores permitidos,
pero NUNCA repite el valor recibido (el LLM puede haber copiado texto del usuario).
"""

import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from moveeasy.application.assistant.tools import ToolFailure, ToolFailureCode

MAX_RAW_TEXT_CHARS = 200  # antes de normalizar: acota el trabajo con entradas enormes


@dataclass(frozen=True)
class IntArg:
    name: str
    description: str
    minimum: int
    maximum: int
    default: int

    def schema(self) -> dict[str, Any]:
        return {
            "type": "integer",
            "minimum": self.minimum,
            "maximum": self.maximum,
            "default": self.default,
            "description": self.description,
        }

    def rule(self) -> str:
        return f"{self.name} debe ser un entero entre {self.minimum} y {self.maximum}"


@dataclass(frozen=True)
class BoolArg:
    name: str
    description: str
    default: bool

    def schema(self) -> dict[str, Any]:
        return {"type": "boolean", "default": self.default, "description": self.description}

    def rule(self) -> str:
        return f"{self.name} debe ser true o false"


@dataclass(frozen=True)
class EnumArg:
    name: str
    description: str
    choices: tuple[str, ...]

    def schema(self) -> dict[str, Any]:
        return {"type": "string", "enum": list(self.choices), "description": self.description}

    def rule(self) -> str:
        return f"{self.name} debe ser uno de: {', '.join(self.choices)}"


@dataclass(frozen=True)
class UuidArg:
    name: str
    description: str
    required: bool = True

    def schema(self) -> dict[str, Any]:
        return {"type": "string", "format": "uuid", "description": self.description}

    def rule(self) -> str:
        return f"{self.name} debe ser un identificador UUID"


@dataclass(frozen=True)
class TextArg:
    """Texto de búsqueda: el tamaño se mide DESPUÉS de normalizar (spec 07c §5.5)."""

    name: str
    description: str
    min_chars: int
    max_chars: int
    required: bool = True

    def schema(self) -> dict[str, Any]:
        return {
            "type": "string",
            "minLength": self.min_chars,
            "maxLength": MAX_RAW_TEXT_CHARS,
            "description": self.description,
        }

    def rule(self) -> str:
        return f"{self.name} debe tener entre {self.min_chars} y {self.max_chars} caracteres"


Arg = IntArg | BoolArg | EnumArg | UuidArg | TextArg


def normalize(text: str) -> str:
    """NFKD, minúsculas, sin diacríticos y con los espacios colapsados («TELÉFONO» → «telefono»)."""
    decomposed = unicodedata.normalize("NFKD", text).casefold()
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(plain.split())


def input_schema(*args: Arg) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {a.name: a.schema() for a in args},
        "required": [a.name for a in args if getattr(a, "required", False)],
        "additionalProperties": False,
    }


def _failure(arg: Arg | None) -> ToolFailure:
    detail = arg.rule() if arg else "argumentos no admitidos"
    return ToolFailure(ToolFailureCode.INVALID_ARGS, f"Argumentos no válidos: {detail}.")


def _parse_one(arg: Arg, value: Any) -> Any | ToolFailure:
    if isinstance(arg, IntArg):
        ok = isinstance(value, int) and not isinstance(value, bool)
        return value if ok and arg.minimum <= value <= arg.maximum else _failure(arg)
    if isinstance(arg, BoolArg):
        return value if isinstance(value, bool) else _failure(arg)
    if not isinstance(value, str):
        return _failure(arg)
    if isinstance(arg, EnumArg):
        return value if value in arg.choices else _failure(arg)
    if isinstance(arg, UuidArg):
        try:
            return UUID(value)
        except ValueError:
            return _failure(arg)
    if len(value) > MAX_RAW_TEXT_CHARS:
        return _failure(arg)
    text = normalize(value)
    return text if arg.min_chars <= len(text) <= arg.max_chars else _failure(arg)


def parse_args(raw: Mapping[str, Any], *args: Arg) -> dict[str, Any] | ToolFailure:
    """Valida y aplica los valores por defecto. Campos desconocidos o ausentes obligatorios,
    tipos erróneos y rangos incumplidos → `invalid_args` (sin lanzar excepciones)."""
    if not isinstance(raw, Mapping) or set(raw) - {a.name for a in args}:
        return _failure(None)
    parsed: dict[str, Any] = {}
    for arg in args:
        value = raw.get(arg.name)
        if value is None:
            if getattr(arg, "required", False):
                return _failure(arg)
            if isinstance(arg, IntArg | BoolArg):
                parsed[arg.name] = arg.default
            continue
        result = _parse_one(arg, value)
        if isinstance(result, ToolFailure):
            return result
        parsed[arg.name] = result
    return parsed
