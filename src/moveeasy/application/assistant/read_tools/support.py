"""Utilidades comunes de las herramientas (spec 07b §5.3, §6 RT-04/RT-05/RT-06, D-B16).

Todo es puro salvo `resolve_move`, que usa el puerto de lectura de mudanzas.
"""

import json
import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, TypeVar
from uuid import UUID

from moveeasy.application.assistant.tools import (
    ToolContext,
    ToolFailure,
    ToolFailureCode,
    ToolSuccess,
)
from moveeasy.application.ports import MoveReader
from moveeasy.domain.inventory import Move

T = TypeVar("T")

TEXT_MAX_CHARS = 80  # 07b §5.3: nombres y notas que ve el LLM
NOT_FOUND_MESSAGE = "No encuentro eso entre tus datos."  # igual para inexistente y ajeno (5.2)
INVALID_ARGS_MESSAGE = "Los argumentos de la herramienta no son válidos."
UNAVAILABLE_MESSAGE = "Ahora mismo no puedo consultar tus datos."
_BOX_ID = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}-(?:pequena|mediana|grande)-\d{1,4}"
)

not_found = ToolFailure(ToolFailureCode.NOT_FOUND, NOT_FOUND_MESSAGE)
invalid_args = ToolFailure(ToolFailureCode.INVALID_ARGS, INVALID_ARGS_MESSAGE)
unavailable = ToolFailure(ToolFailureCode.UNAVAILABLE, UNAVAILABLE_MESSAGE)


@dataclass(frozen=True)
class ToolLimits:
    max_items: int = 50
    max_result_chars: int = 6000


def clean_text(value: str, max_chars: int = TEXT_MAX_CHARS) -> str:
    """Texto libre del usuario antes de dárselo al LLM: sin saltos de línea, caracteres de control,
    de formato ni invisibles (p. ej. el *override* bidireccional U+202E), con los espacios
    colapsados y recortado a `max_chars` (con «…»). No elimina contenido legítimo: es solo forma."""
    normalized = unicodedata.normalize("NFC", value)
    pieces: list[str] = []
    for char in normalized:
        category = unicodedata.category(char)
        if category in {"Cc", "Zl", "Zp"} or char.isspace():
            pieces.append(" ")
        elif category in {"Cf", "Cs", "Co", "Cn"}:
            continue
        else:
            pieces.append(char)
    text = " ".join("".join(pieces).split())
    return text if len(text) <= max_chars else text[: max_chars - 1].rstrip() + "…"


def m3_exact(value: Decimal | None) -> str | None:
    """Volumen unitario exacto, como lo muestra la API (un libro mide 0,001 m³)."""
    return None if value is None else format(value.normalize(), "f")


def m3_2dp(value: Decimal | None) -> str | None:
    """Volumen total a 2 decimales, como las pantallas de la mudanza y del plan."""
    return None if value is None else str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def limit_list(items: Sequence[T], max_items: int) -> tuple[list[T], bool, int]:
    """Primeros `max_items` elementos, si se recortó y el total real (07b §5.3)."""
    total = len(items)
    return list(items[:max_items]), total > max_items, total


def success_with_list(
    build: Callable[[list[Any]], dict[str, Any]],
    items: Sequence[Any],
    limits: ToolLimits,
) -> ToolSuccess:
    """Resultado con una lista principal acotada por nº de elementos Y por tamaño serializado: si
    `build(lista)` excede `max_result_chars`, se deja el MAYOR prefijo que quepa (búsqueda binaria)
    y se marca `truncated`. `total` es siempre el recuento real."""
    shown, truncated, total = limit_list(items, limits.max_items)
    if shown and _size(build(shown)) > limits.max_result_chars:
        truncated = True
        low, high = 0, len(shown)  # `low` cabe siempre (lista vacía); `high` no cabe
        while high - low > 1:
            middle = (low + high) // 2
            if _size(build(shown[:middle])) <= limits.max_result_chars:
                low = middle
            else:
                high = middle
        shown = shown[:low]
    return ToolSuccess(build(shown), truncated=truncated, total=total)


def _size(data: Mapping[str, Any]) -> int:
    return len(json.dumps(data, ensure_ascii=False, default=str))


# --- Argumentos ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Arg:
    """Un argumento de entrada. `kind`: `uuid`, `box_id` o `enum` (con `choices`)."""

    name: str
    kind: str
    description: str
    required: bool = False
    choices: tuple[str, ...] = ()

    def schema(self) -> dict[str, Any]:
        if self.kind == "enum":
            return {"type": "string", "enum": list(self.choices), "description": self.description}
        return {"type": "string", "description": self.description}


def input_schema(*args: Arg) -> dict[str, Any]:
    """JSON Schema del objeto de entrada. Cerrado (`additionalProperties: false`, RT-04) y sin
    `user_id` (D2): la identidad la pone siempre el servidor."""
    return {
        "type": "object",
        "properties": {arg.name: arg.schema() for arg in args},
        "required": [arg.name for arg in args if arg.required],
        "additionalProperties": False,
    }


def parse_args(raw: Mapping[str, Any], *specs: Arg) -> dict[str, Any] | ToolFailure:
    """Valida los argumentos del LLM. Desconocidos, ausentes obligatorios o mal formados →
    `invalid_args` (RT-04, RT-05). Devuelve UUID ya parseados y los demás tal cual."""
    known = {spec.name: spec for spec in specs}
    if set(raw) - set(known):
        return invalid_args
    parsed: dict[str, Any] = {}
    for spec in specs:
        value = raw.get(spec.name)
        if value is None:
            if spec.required:
                return invalid_args
            continue
        if not isinstance(value, str):
            return invalid_args
        if spec.kind == "uuid":
            try:
                parsed[spec.name] = UUID(value)
            except ValueError:
                return invalid_args
        elif spec.kind == "box_id":
            if not _BOX_ID.fullmatch(value):
                return invalid_args
            parsed[spec.name] = value
        elif spec.kind == "enum":
            if value not in spec.choices:
                return invalid_args
            parsed[spec.name] = value
        else:  # pragma: no cover - configuración de la herramienta, no entrada
            raise ValueError(f"tipo de argumento desconocido: {spec.kind}")
    return parsed


# --- Mudanza por defecto (D-B1, RT-06, D-B16) ----------------------------------------------------


@dataclass(frozen=True)
class MoveScope:
    move: Move
    other_moves_exist: bool


async def resolve_move(
    moves: MoveReader, context: ToolContext, move_id: UUID | None
) -> MoveScope | None | ToolFailure:
    """Qué mudanza consulta la herramienta.

    - `move_id` explícito: debe ser del usuario; si no, `not_found` (igual que si no existe).
    - Sin él: la de la pantalla (`context.default_move_id`, ya validada) o la última modificada.
    - Sin mudanzas: `None` (el llamador devuelve lista vacía, RA-10).

    Una sola consulta filtrada por propietario (`list_by_owner`): inexistente y ajena son
    indistinguibles y cuestan lo mismo.
    """
    mine = await moves.list_by_owner(context.user_id)
    if not mine:
        return None if move_id is None else not_found
    wanted = move_id or context.default_move_id
    if move_id is not None:
        chosen = next((m for m in mine if m.id == move_id), None)
        if chosen is None:
            return not_found
    elif wanted is not None and any(m.id == wanted for m in mine):
        chosen = next(m for m in mine if m.id == wanted)
    else:
        chosen = max(mine, key=lambda m: (m.updated_at, m.created_at, str(m.id)))
    return MoveScope(chosen, other_moves_exist=len(mine) > 1)
