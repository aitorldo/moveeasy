"""Spec 08 §4 y §7: `LabelRenderer` con ReportLab.

Decisiones de seguridad y accesibilidad:
- El texto se dibuja con `drawString` y NUNCA con `Paragraph`: no existe marcado que interpretar,
  así que un `<b>` o un `&` de un nombre de usuario sale literal (A03).
- Aunque el dominio ya sanea, aquí se vuelve a filtrar contra el mapa de glifos de la fuente:
  ningún carácter sin glifo llega al PDF (saldría como un recuadro).
- Blanco y negro puro, sin rellenos oscuros; los iconos (copa rota, flechas) son vectores propios.
- Todas las etiquetas se dibujan en un recuadro de referencia de 271 × 180 pt; en A6 se escala.
"""

import os
import threading
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO

import reportlab
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.pagesizes import A4, A6, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from moveeasy.application.ports import LabelRenderer
from moveeasy.domain.labels import ELLIPSIS, UNSUPPORTED_CHAR, BoxLabel, LabelLayout
from moveeasy.infrastructure.pdf.texts import LABEL_TEXTS, LANGUAGE, SIZE_NAMES

# Bitstream Vera Sans viene con ReportLab (licencia libre: permite usar, embeber en documentos y
# redistribuir; ver reportlab/fonts/bitstream-vera-license.txt). El PDF lleva solo un subset.
_FONTS_DIR = os.path.join(os.path.dirname(reportlab.__file__), "fonts")
REGULAR, BOLD = "MoveEasy-Sans", "MoveEasy-Sans-Bold"
_FONT_FILES = {REGULAR: "Vera.ttf", BOLD: "VeraBd.ttf"}

# Recuadro de referencia de una etiqueta (puntos). A4: 99 × 67 mm con 5 pt de margen interior
REF_W, REF_H = 271.0, 180.0
NUMBER_SIZE = 48.0  # spec 08 §4: el número de caja, ≥ 48 pt
NUMBER_MIN_SIZE = 30.0  # solo si el total tiene 4 cifras o más y no cabe a 48
TEXT_SIZE = 9.0  # tamaño mínimo de texto
LEADING = 10.0
RIGHT_COL_W = 80.0
QR_SIZE = 52.0
GUTTER = 6.0

SHEET_COLS, SHEET_ROWS = 2, 4
CELL_W, CELL_H = 99 * mm, 67 * mm
CELL_PAD = 5.0
MARK_LEN = 3 * mm
A6_PAD = 14.0

_lock = threading.Lock()  # los TTFont registrados son globales: una renderización a la vez
_glyphs: dict[str, frozenset[int]] = {}


def _ensure_fonts() -> None:
    if _glyphs:
        return
    for name, file in _FONT_FILES.items():
        font = TTFont(name, os.path.join(_FONTS_DIR, file))
        pdfmetrics.registerFont(font)
        _glyphs[name] = frozenset(font.face.charToGlyph)


def printable(text: str) -> str:
    """Último filtro antes de dibujar: sin controles y sin caracteres que la fuente no dibuja."""
    known = _glyphs[REGULAR] & _glyphs[BOLD]
    out: list[str] = []
    for ch in unicodedata.normalize("NFC", text):
        if ch.isspace():
            ch = " "
        elif unicodedata.category(ch)[0] == "C":
            continue
        elif ord(ch) not in known:
            ch = UNSUPPORTED_CHAR
        out.append(ch)
    return "".join(out)


def _width(text: str, font: str, size: float) -> float:
    return float(pdfmetrics.stringWidth(text, font, size))


def _fit(text: str, font: str, size: float, max_width: float) -> str:
    """Trunca con «…» hasta que el texto cabe en `max_width`."""
    if _width(text, font, size) <= max_width:
        return text
    while text and _width(text + ELLIPSIS, font, size) > max_width:
        text = text[:-1]
    return text.rstrip() + ELLIPSIS


def _with_ellipsis(text: str, font: str, size: float, max_width: float) -> str:
    base = text.rstrip(ELLIPSIS + " ")
    while base and _width(base + ELLIPSIS, font, size) > max_width:
        base = base[:-1]
    return base.rstrip() + ELLIPSIS


def _wrap(text: str, font: str, size: float, max_width: float, max_lines: int) -> list[str]:
    """Ajuste de palabras a `max_lines` líneas como máximo; lo que sobra se trunca con «…»."""
    pieces: list[str] = []
    for word in text.split():
        while _width(word, font, size) > max_width:  # palabra más larga que la línea: se parte
            cut = len(word)
            while cut > 1 and _width(word[:cut], font, size) > max_width:
                cut -= 1
            pieces.append(word[:cut])
            word = word[cut:]
        if word:
            pieces.append(word)
    lines: list[str] = []
    current = ""
    for piece in pieces:
        candidate = f"{current} {piece}".strip()
        if current and _width(candidate, font, size) > max_width:
            lines.append(current)
            current = piece
        else:
            current = candidate
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = _with_ellipsis(lines[-1], font, size, max_width)
    return lines


@dataclass(frozen=True)
class _Fragments:
    """Líneas de contenido ya maquetadas y cuántas se han quedado fuera por falta de sitio."""

    rows: list[list[str]]
    hidden: int


class ReportLabLabelRenderer(LabelRenderer):
    def render(self, labels: Sequence[BoxLabel], layout: LabelLayout) -> bytes:
        with _lock:
            _ensure_fonts()
            buffer = BytesIO()
            page = A4 if layout is LabelLayout.SHEET_A4 else landscape(A6)
            canvas = Canvas(
                buffer,
                pagesize=page,
                pageCompression=1,
                lang=LANGUAGE,
                invariant=1,
                initialFontName=REGULAR,  # sin Helvetica declarada: todo va con fuente embebida
                initialFontSize=TEXT_SIZE,
            )
            canvas.setTitle(LABEL_TEXTS["doc_title"])
            canvas.setSubject(LABEL_TEXTS["doc_subject"])
            canvas.setAuthor(LABEL_TEXTS["doc_author"])
            canvas.setCreator(LABEL_TEXTS["doc_author"])
            if layout is LabelLayout.SHEET_A4:
                self._sheets(canvas, labels)
            else:
                self._singles(canvas, labels)
            canvas.save()
            return buffer.getvalue()

    # --- Páginas -----------------------------------------------------------------------------

    def _sheets(self, canvas: Canvas, labels: Sequence[BoxLabel]) -> None:
        per_page = SHEET_COLS * SHEET_ROWS
        page_w, page_h = A4
        x0 = (page_w - SHEET_COLS * CELL_W) / 2
        y_top = page_h - (page_h - SHEET_ROWS * CELL_H) / 2
        for start in range(0, len(labels), per_page):
            self._cut_marks(canvas, x0, y_top)
            for offset, label in enumerate(labels[start : start + per_page]):
                col, row = offset % SHEET_COLS, offset // SHEET_COLS
                left = x0 + col * CELL_W
                bottom = y_top - (row + 1) * CELL_H
                self._cell_border(canvas, left, bottom)
                canvas.saveState()
                canvas.translate(left + CELL_PAD, bottom + CELL_PAD)
                self._label(canvas, label)
                canvas.restoreState()
            canvas.showPage()

    def _singles(self, canvas: Canvas, labels: Sequence[BoxLabel]) -> None:
        page_w, page_h = landscape(A6)
        scale = min((page_w - 2 * A6_PAD) / REF_W, (page_h - 2 * A6_PAD) / REF_H)
        left = (page_w - REF_W * scale) / 2
        bottom = (page_h - REF_H * scale) / 2
        for label in labels:
            canvas.saveState()
            canvas.translate(left, bottom)
            canvas.scale(scale, scale)
            self._label(canvas, label)
            canvas.restoreState()
            canvas.showPage()

    @staticmethod
    def _cut_marks(canvas: Canvas, x0: float, y_top: float) -> None:
        """Marcas discretas en los márgenes, nunca sobre una etiqueta."""
        canvas.saveState()
        canvas.setLineWidth(0.4)
        canvas.setStrokeGray(0.4)
        y_bottom = y_top - SHEET_ROWS * CELL_H
        for col in range(SHEET_COLS + 1):
            x = x0 + col * CELL_W
            canvas.line(x, y_top + 2, x, y_top + 2 + MARK_LEN)
            canvas.line(x, y_bottom - 2, x, y_bottom - 2 - MARK_LEN)
        right = x0 + SHEET_COLS * CELL_W
        for row in range(SHEET_ROWS + 1):
            y = y_top - row * CELL_H
            canvas.line(x0 - 2, y, x0 - 2 - MARK_LEN, y)
            canvas.line(right + 2, y, right + 2 + MARK_LEN, y)
        canvas.restoreState()

    @staticmethod
    def _cell_border(canvas: Canvas, left: float, bottom: float) -> None:
        canvas.saveState()
        canvas.setLineWidth(0.4)
        canvas.setStrokeGray(0.55)
        canvas.setDash(2, 2)
        canvas.rect(left, bottom, CELL_W, CELL_H)
        canvas.restoreState()

    # --- Una etiqueta (origen abajo-izquierda del recuadro de referencia) ------------------

    def _label(self, canvas: Canvas, label: BoxLabel) -> None:
        canvas.setFillGray(0)
        canvas.setStrokeGray(0)
        left_w = REF_W - RIGHT_COL_W - GUTTER
        top = REF_H

        number_size = self._number(canvas, label, left_w, top)
        number_h = number_size + 4
        self._right_column(canvas, label, top)

        y = top - number_h - 12
        self._header(canvas, label, left_w, y)
        footer_h = 12.0
        self._footer(canvas, label)
        area_top = y - 6
        area_bottom = footer_h + 4
        self._contents(canvas, label, left_w, area_top, area_bottom)

    @staticmethod
    def _header(canvas: Canvas, label: BoxLabel, max_width: float, y: float) -> None:
        """«Habitación · Tamaño»: se reduce la letra antes de truncar y, si aun así no cabe, se
        recorta solo el nombre de la habitación (el tamaño de la caja siempre se lee)."""
        room = printable(label.room_name)
        size_name = SIZE_NAMES[label.size]
        text = LABEL_TEXTS["room_and_size"].format(room=room, size=size_name)
        size = 12.0
        while size > TEXT_SIZE and _width(text, BOLD, size) > max_width:
            size -= 1
        if _width(text, BOLD, size) > max_width:
            tail = LABEL_TEXTS["room_and_size"].format(room="", size=size_name)
            room = _fit(room, BOLD, size, max_width - _width(tail, BOLD, size))
            text = LABEL_TEXTS["room_and_size"].format(room=room, size=size_name)
        canvas.setFont(BOLD, size)
        canvas.drawString(0, y, text)

    @staticmethod
    def _number(canvas: Canvas, label: BoxLabel, max_width: float, top: float) -> float:
        text = LABEL_TEXTS["number_format"].format(number=label.number, total=label.total)
        size = NUMBER_SIZE
        while size > NUMBER_MIN_SIZE and _width(text, BOLD, size) > max_width:
            size -= 1
        canvas.setFont(BOLD, size)
        canvas.drawString(0, top - size * 0.8, text)
        return size

    def _right_column(self, canvas: Canvas, label: BoxLabel, top: float) -> None:
        col_x = REF_W - RIGHT_COL_W
        qr_x = col_x + (RIGHT_COL_W - QR_SIZE) / 2
        qr_y = top - QR_SIZE
        self._qr(canvas, label.reference_code, qr_x, qr_y)
        code = printable(label.reference_code)
        canvas.setFont(REGULAR, TEXT_SIZE)
        canvas.drawCentredString(col_x + RIGHT_COL_W / 2, qr_y - 10, code)
        if label.is_fragile:
            block_top = qr_y - 18
            block_bottom = 16.0
            self._fragile_block(canvas, col_x, block_bottom, RIGHT_COL_W, block_top - block_bottom)

    @staticmethod
    def _qr(canvas: Canvas, value: str, x: float, y: float) -> None:
        widget = QrCodeWidget(value, barLevel="M", barBorder=1)
        widget.barWidth = widget.barHeight = QR_SIZE
        drawing = Drawing(QR_SIZE, QR_SIZE)
        drawing.add(widget)
        renderPDF.draw(drawing, canvas, x, y)

    def _fragile_block(
        self, canvas: Canvas, x: float, y: float, width: float, height: float
    ) -> None:
        """Recuadro con borde (no depende del color): copa rota, FRÁGIL y ESTE LADO ARRIBA ↑↑."""
        canvas.saveState()
        canvas.setLineWidth(1.6)
        canvas.rect(x, y, width, height)
        center = x + width / 2
        glass_top = y + height - 6
        self._broken_glass(canvas, center, glass_top, 32)
        canvas.setFont(BOLD, 14)
        canvas.drawCentredString(center, glass_top - 32 - 14, LABEL_TEXTS["fragile"])
        canvas.setFont(BOLD, TEXT_SIZE)
        line_y = glass_top - 32 - 14 - 12
        canvas.drawCentredString(center, line_y, LABEL_TEXTS["this_side_up_1"])
        canvas.drawCentredString(center, line_y - 10, LABEL_TEXTS["this_side_up_2"])
        arrow_y = max(y + 4, line_y - 10 - 16)
        self._arrow_up(canvas, center - 12, arrow_y, 12)
        self._arrow_up(canvas, center + 12, arrow_y, 12)
        canvas.restoreState()

    @staticmethod
    def _broken_glass(canvas: Canvas, cx: float, top: float, size: float) -> None:
        """Copa con el borde roto en zigzag y una grieta, trazada con primitivas."""
        s = size / 32
        canvas.setLineWidth(1.4)
        canvas.setLineJoin(1)
        path = canvas.beginPath()
        path.moveTo(cx - 9 * s, top - 14 * s)  # lado izquierdo del cuenco
        path.lineTo(cx - 10 * s, top)  # borde roto, en zigzag
        path.lineTo(cx - 5 * s, top - 6 * s)
        path.lineTo(cx - 1 * s, top - 1 * s)
        path.lineTo(cx + 3 * s, top - 7 * s)
        path.lineTo(cx + 6 * s, top - 2 * s)
        path.lineTo(cx + 9 * s, top - 14 * s)  # lado derecho
        path.curveTo(cx + 9 * s, top - 20 * s, cx + 2 * s, top - 22 * s, cx, top - 22 * s)
        path.curveTo(cx - 2 * s, top - 22 * s, cx - 9 * s, top - 20 * s, cx - 9 * s, top - 14 * s)
        canvas.drawPath(path, stroke=1, fill=0)
        canvas.line(cx, top - 22 * s, cx, top - 28 * s)  # pie
        canvas.line(cx - 7 * s, top - 29 * s, cx + 7 * s, top - 29 * s)  # base
        canvas.line(cx - 2 * s, top - 9 * s, cx + 1 * s, top - 15 * s)  # grieta
        canvas.line(cx + 1 * s, top - 15 * s, cx - 1 * s, top - 19 * s)

    @staticmethod
    def _arrow_up(canvas: Canvas, cx: float, y: float, height: float) -> None:
        canvas.setLineWidth(1.6)
        canvas.line(cx, y, cx, y + height)
        canvas.line(cx, y + height, cx - 4, y + height - 5)
        canvas.line(cx, y + height, cx + 4, y + height - 5)

    @staticmethod
    def _footer(canvas: Canvas, label: BoxLabel) -> None:
        move = printable(label.move_name)
        if label.move_date is None:
            text = LABEL_TEXTS["footer_without_date"].format(move=move)
        else:
            date = label.move_date.strftime(LABEL_TEXTS["date_format"])
            text = LABEL_TEXTS["footer_with_date"].format(move=move, date=date)
        canvas.setFont(REGULAR, TEXT_SIZE)
        canvas.drawString(0, 1, _fit(text, REGULAR, TEXT_SIZE, REF_W))

    def _contents(
        self, canvas: Canvas, label: BoxLabel, width: float, top: float, bottom: float
    ) -> None:
        fragments = self._layout_lines(label, width, int((top - bottom) // LEADING))
        rows = fragments.rows
        y = top - TEXT_SIZE
        if not label.lines:
            canvas.setFont(REGULAR, TEXT_SIZE)
            canvas.drawString(0, y, LABEL_TEXTS["mixed_contents"])
            return
        for row, source in zip(rows, label.lines, strict=False):
            font = BOLD if source.fragile else REGULAR
            canvas.setFont(font, TEXT_SIZE)
            for text in row:
                canvas.drawString(0, y, text)
                y -= LEADING
        hidden = label.hidden_count + fragments.hidden
        if hidden:
            canvas.setFont(BOLD, TEXT_SIZE)
            key = "more_one" if hidden == 1 else "more_many"
            canvas.drawString(0, y, _fit(LABEL_TEXTS[key].format(n=hidden), BOLD, TEXT_SIZE, width))

    @staticmethod
    def _layout_lines(label: BoxLabel, width: float, capacity: int) -> _Fragments:
        """Cada objeto ocupa 1 o 2 líneas (spec 08 §5.3). Si no caben todos, los últimos pasan al
        resumen «+ N objetos más»; siempre se reserva una línea para ese resumen."""
        rows: list[list[str]] = []
        used = 0
        for position, line in enumerate(label.lines):
            font = BOLD if line.fragile else REGULAR
            text = printable(line.text)
            if line.estimated:
                text += LABEL_TEXTS["estimated_suffix"]
            elif line.quantity is not None:
                text = LABEL_TEXTS["quantity_format"].format(quantity=line.quantity, text=text)
            wrapped = _wrap(text, font, TEXT_SIZE, width, max_lines=2) or [""]
            more_after = len(label.lines) - position - 1 + label.hidden_count > 0
            room = capacity - used - (1 if more_after else 0)
            if len(wrapped) > room >= 1:  # una sola línea (truncada) antes que perder el objeto
                wrapped = _wrap(text, font, TEXT_SIZE, width, max_lines=1)
            elif room < 1:
                return _Fragments(rows, len(label.lines) - position)
            rows.append(wrapped)
            used += len(wrapped)
        return _Fragments(rows, 0)
