"""Spec 08: etiquetas de cajas. Dominio puro (sin ReportLab ni framework): decide QUÉ lleva cada
etiqueta; cómo se dibuja es cosa del puerto `LabelRenderer`."""

import hashlib
import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from uuid import UUID

from moveeasy.domain.box_allocation import BOX_ORDER, BoxLine, PlanBox
from moveeasy.domain.constants import (
    LABEL_MOVE_MAX_CHARS,
    LABEL_NAME_MAX_CHARS,
    LABEL_ROOM_MAX_CHARS,
    MAX_ITEMS_PER_LABEL,
)
from moveeasy.domain.enums import BoxSize, ContentKind
from moveeasy.domain.plan_calculator import RoomPlan

ELLIPSIS = "…"
UNSUPPORTED_CHAR = "?"

# Etiquetas en español del contenido estimado (spec 02): la clave interna no se muestra
CONTENT_KIND_LABELS: dict[ContentKind, str] = {
    ContentKind.LIBROS: "Libros",
    ContentKind.ROPA: "Ropa",
    ContentKind.TEXTIL: "Textil",
    ContentKind.VARIOS: "Objetos varios",
    ContentKind.MENAJE: "Menaje",
    ContentKind.ELECTRONICA: "Electrónica",
}

# Sin 0, O, 1, I ni L: el código se lee en voz alta y se copia a mano
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_SHORT_LENGTH = 4
_BOX_ID_NUMBER = re.compile(r"-(\d+)$")


class LabelLayout(StrEnum):
    SHEET_A4 = "sheet_a4"  # rejilla 2 × 4
    SINGLE_A6 = "single_a6"  # una etiqueta por página


def _supported(ch: str) -> bool:
    """Latin básico, Latin-1, Latin Extendido-A y la puntuación general habitual: lo que una
    fuente latina estándar dibuja. El resto (emojis, CJK...) se sustituye por «?»."""
    code = ord(ch)
    return 0x20 <= code <= 0x7E or 0xA1 <= code <= 0x17F or 0x2010 <= code <= 0x2027 or ch == "€"


def sanitize_label_text(value: str, max_chars: int) -> str:
    """Texto de usuario → texto seguro para una etiqueta (spec 08 §5.3): NFC, sin caracteres de
    control (los saltos y tabuladores pasan a espacio), sin caracteres fuera de la fuente, espacios
    colapsados y truncado a `max_chars` (con «…» incluido). Nunca lanza."""
    text = unicodedata.normalize("NFC", value)
    out: list[str] = []
    for ch in text:
        if ch.isspace():
            ch = " "
        elif unicodedata.category(ch)[0] == "C":
            continue  # control, formato (ZWJ...), sustitutos: se eliminan
        elif not _supported(ch):
            ch = UNSUPPORTED_CHAR
        if (ch == " " or ch == UNSUPPORTED_CHAR) and out and out[-1] == ch:
            continue  # colapsa espacios y «???» de un emoji compuesto
        out.append(ch)
    text = "".join(out).strip()
    if len(text) > max_chars:
        text = text[: max_chars - 1].rstrip() + ELLIPSIS
    return text


def reference_code(move_id: UUID, number: int) -> str:
    """`ME-<move_short>-<nº>`: determinista y opaco (spec 08 §5.4). `move_short` sale de un hash,
    así que no permite reconstruir el id de la mudanza."""
    digest = hashlib.sha256(move_id.bytes).digest()
    short = "".join(_CODE_ALPHABET[b % len(_CODE_ALPHABET)] for b in digest[:_SHORT_LENGTH])
    return f"ME-{short}-{number:02d}"


@dataclass(frozen=True)
class LabelLine:
    text: str  # ya saneado y truncado
    quantity: int | None  # None en el contenido estimado (no es una cantidad contada)
    fragile: bool
    estimated: bool


@dataclass(frozen=True)
class BoxLabel:
    number: int
    total: int  # cajas de la MUDANZA, no del filtro
    room_name: str
    size: BoxSize
    lines: tuple[LabelLine, ...]
    hidden_count: int  # líneas que no caben y se resumen como «+ N más»
    is_fragile: bool
    reference_code: str
    move_name: str
    move_date: date | None


@dataclass(frozen=True)
class NumberedBox:
    number: int
    room_key: str
    box: PlanBox


def _box_sequence(box: PlanBox) -> int:
    match = _BOX_ID_NUMBER.search(box.id)
    return int(match.group(1)) if match else 0


def number_plan_boxes(rooms: Iterable[RoomPlan]) -> tuple[NumberedBox, ...]:
    """Numeración global y determinista (spec 08 §5.1): habitaciones en el orden del plan, y en
    cada una por tamaño (pequeña, mediana, grande) y después por el `n` del id."""
    numbered: list[NumberedBox] = []
    for room in rooms:
        ordered = sorted(room.boxes, key=lambda b: (BOX_ORDER.index(b.size), _box_sequence(b)))
        for box in ordered:
            numbered.append(NumberedBox(len(numbered) + 1, room.room_key, box))
    return tuple(numbered)


class LabelContentPolicy:
    """Construye un `BoxLabel` desde una caja del plan (spec 08 §3 y §5.3)."""

    def __init__(self, max_items: int = MAX_ITEMS_PER_LABEL) -> None:
        self._max_items = max_items

    def build(
        self,
        numbered: NumberedBox,
        *,
        total: int,
        room_name: str,
        move_id: UUID,
        move_name: str,
        move_date: date | None,
    ) -> BoxLabel:
        lines = self._lines(numbered.box.lines)
        return BoxLabel(
            number=numbered.number,
            total=total,
            room_name=sanitize_label_text(room_name, LABEL_ROOM_MAX_CHARS),
            size=numbered.box.size,
            lines=lines[: self._max_items],
            hidden_count=max(len(lines) - self._max_items, 0),
            is_fragile=numbered.box.fragile or any(line.fragile for line in numbered.box.lines),
            reference_code=reference_code(move_id, numbered.number),
            move_name=sanitize_label_text(move_name, LABEL_MOVE_MAX_CHARS),
            move_date=move_date,
        )

    @staticmethod
    def _lines(lines: Sequence[BoxLine]) -> tuple[LabelLine, ...]:
        # Frágiles primero, luego más cantidad y, a igualdad, por nombre (orden total y estable)
        ordered = sorted(lines, key=lambda ln: (not ln.fragile, -ln.quantity, ln.label))
        return tuple(
            LabelLine(
                text=_line_text(line),
                quantity=None if line.estimated else line.quantity,
                fragile=line.fragile,
                estimated=line.estimated,
            )
            for line in ordered
        )


def _line_text(line: BoxLine) -> str:
    if line.estimated:
        try:
            return CONTENT_KIND_LABELS[ContentKind(line.label)]
        except ValueError:
            pass  # etiqueta no reconocida: se trata como texto no confiable
    return sanitize_label_text(line.label, LABEL_NAME_MAX_CHARS)
