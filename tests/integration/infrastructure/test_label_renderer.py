"""Spec 08 §4, §5.3, §11 y CA-1..CA-4, CA-7, CA-10: ReportLabLabelRenderer verificado con pypdf."""

import io
import time
from datetime import date

import pytest
from pypdf import PdfReader

from moveeasy.domain.enums import BoxSize
from moveeasy.domain.labels import BoxLabel, LabelLayout, LabelLine, sanitize_label_text
from moveeasy.infrastructure.pdf.reportlab_renderer import (
    BOLD,
    NUMBER_SIZE,
    REGULAR,
    ReportLabLabelRenderer,
    printable,
)
from moveeasy.infrastructure.pdf.texts import LABEL_TEXTS


def label(number=7, total=32, *, fragile=False, lines=None, room="Cocina", move="Piso nuevo", **kw):
    return BoxLabel(
        number=number,
        total=total,
        room_name=room,
        size=kw.get("size", BoxSize.MEDIANA),
        lines=tuple(lines if lines is not None else [LabelLine("Platos llanos", 12, False, False)]),
        hidden_count=kw.get("hidden", 0),
        is_fragile=fragile,
        reference_code=f"ME-7K3Q-{number:02d}",
        move_name=move,
        move_date=kw.get("when", date(2026, 11, 1)),
    )


def render(labels, layout=LabelLayout.SHEET_A4) -> PdfReader:
    pdf = ReportLabLabelRenderer().render(labels, layout)
    assert pdf.startswith(b"%PDF")
    return PdfReader(io.BytesIO(pdf))


def text_of(reader: PdfReader, page=0) -> str:
    return reader.pages[page].extract_text()


# --- Páginas por layout (CA-1, CA-4, caso 3) ----------------------------------------------------


@pytest.mark.parametrize(("count", "pages"), [(1, 1), (7, 1), (8, 1), (9, 2), (16, 2), (17, 3)])
def test_ca1_sheet_a4_has_ceil_n_over_8_pages(count, pages):
    reader = render([label(i + 1, count) for i in range(count)])
    assert len(reader.pages) == pages


def test_case3_nine_labels_leave_one_on_the_second_page():
    reader = render([label(i + 1, 9) for i in range(9)])
    assert "09 / 9" in text_of(reader, 1) and "08 / 9" not in text_of(reader, 1)
    assert "08 / 9" in text_of(reader, 0)


def test_ca1_sheet_is_a4_portrait():
    box = render([label()]).pages[0].mediabox
    assert (round(float(box.width)), round(float(box.height))) == (595, 842)


def test_ca4_single_a6_has_exactly_one_label_per_page_in_landscape():
    reader = render([label(i + 1, 3) for i in range(3)], LabelLayout.SINGLE_A6)
    assert len(reader.pages) == 3
    box = reader.pages[0].mediabox
    assert float(box.width) > float(box.height)
    assert (round(float(box.width)), round(float(box.height))) == (420, 298)
    for i in range(3):
        assert f"0{i + 1} / 3" in text_of(reader, i)


# --- Contenido (CA-2, CA-3) -----------------------------------------------------------------------


def test_ca2_label_shows_number_room_size_content_code_and_footer():
    text = text_of(render([label()]))
    for expected in ("07 / 32", "Cocina", "Mediana", "12 × Platos llanos", "ME-7K3Q-07"):
        assert expected in text
    assert "Piso nuevo" in text and "01/11/2026" in text


def test_case16_footer_without_date_has_no_date():
    text = text_of(render([label(when=None)]))
    assert "Piso nuevo" in text and "/2026" not in text and "Piso nuevo ·" not in text


def test_ca3_fragile_box_shows_fragile_mark_and_this_side_up():
    text = text_of(render([label(fragile=True)]))
    assert LABEL_TEXTS["fragile"] in text and "ESTE LADO" in text and "ARRIBA" in text


def test_ca3_non_fragile_box_has_no_fragile_mark():
    text = text_of(render([label(fragile=False)]))
    assert "FRÁGIL" not in text and "ARRIBA" not in text


def test_case4_box_without_lines_says_varied_content():
    assert "Contenido variado" in text_of(render([label(lines=[])]))


def test_case5_hidden_lines_are_summarised_in_plural_and_singular():
    assert "+ 4 objetos más (ver app)" in text_of(render([label(hidden=4)]))
    assert "+ 1 objeto más (ver app)" in text_of(render([label(hidden=1)]))


def test_estimated_lines_are_marked_as_estimated_without_quantity():
    lines = [LabelLine("Libros", None, False, True)]
    assert "Libros (estimado)" in text_of(render([label(lines=lines)]))


def test_case9_label_has_no_weight_or_heavy_warning():
    text = text_of(render([label(fragile=True)]))
    assert "kg" not in text and "PESADA" not in text


def test_case14_numbering_keeps_global_number_and_total():
    text = text_of(render([label(7, 32)]))
    assert "07 / 32" in text


def test_full_8_lines_and_summary_fit_when_names_are_short():
    lines = [LabelLine(f"Objeto {i}", i + 1, False, False) for i in range(8)]
    text = text_of(render([label(lines=lines, hidden=2)], LabelLayout.SINGLE_A6))
    for i in range(8):
        assert f"Objeto {i}" in text
    assert "+ 2 objetos más (ver app)" in text


def test_content_that_does_not_fit_is_summarised_instead_of_overflowing():
    long_name = "ñ" * 20 + " " + "a" * 20 + " " + "b" * 20  # 2 líneas cada uno
    lines = [LabelLine(long_name, 1, False, False) for _ in range(8)]
    text = text_of(render([label(lines=lines)]))
    assert "objetos más (ver app)" in text


# --- Número grande (§4) ---------------------------------------------------------------------------


def test_number_is_at_least_48pt_for_normal_totals():
    sizes = []
    reader = render([label(99, 99)])
    reader.pages[0].extract_text(visitor_text=lambda t, cm, tm, fd, fs: sizes.append((t, fs)))
    big = [fs for t, fs in sizes if "99" in t]
    assert big and max(big) >= NUMBER_SIZE


def test_no_text_is_smaller_than_9pt():
    sizes = []
    reader = render([label(fragile=True), label(8, 32, lines=[])])
    reader.pages[0].extract_text(
        visitor_text=lambda t, cm, tm, fd, fs: sizes.append(fs) if t.strip() else None
    )
    assert sizes and min(sizes) >= 9


# --- Texto malicioso (CA-7, casos 6 y 7) -------------------------------------------------------


MALICIOUS = (
    '<b>negrita</b> <font color="red">&amp; %s {0} \\ ( ) "comillas" \'x\' <img src=x onerror=1>'
)


def test_ca7_markup_in_user_text_appears_literally_and_is_not_interpreted():
    hostile = sanitize_label_text(MALICIOUS, 60)
    lines = [LabelLine(hostile, 2, False, False)]
    text = text_of(
        render([label(lines=lines, room=sanitize_label_text("<b>Sala</b>", 30), move="&amp;<i>x")])
    )
    assert "<b>negrita</b>" in text.replace("\n", " ") or "<b>negrita</b>" in text
    assert "<b>Sala</b>" in text and "&amp;<i>x" in text


def test_ca7_renderer_also_filters_text_that_bypasses_the_domain():
    raw = "ok \x00\x1b‮ 🍷 漢 \U0010ffff fin"
    lines = [LabelLine(raw, 1, False, False)]
    reader = render([label(lines=lines, room=raw, move=raw)])  # sin sanear: el renderer lo filtra
    text = text_of(reader)
    assert "ok" in text and "fin" in text
    assert "\x00" not in text and "🍷" not in text and "漢" not in text


def test_case6_spanish_characters_are_embedded_and_extractable():
    lines = [LabelLine("¿Cañón? ¡Último piñón! ÁÉÍÓÚ üÜ", 1, False, False)]
    assert "¿Cañón? ¡Último piñón! ÁÉÍÓÚ üÜ" in text_of(render([label(lines=lines)]))


def test_case6_300_char_names_do_not_break_layout_or_overflow_the_page():
    huge = sanitize_label_text("palabrasinespacios" * 30, 60)
    reader = render(
        [label(room="r" * 30, move="m" * 40, lines=[LabelLine(huge, 1, False, False)])] * 8
    )
    assert len(reader.pages) == 1


def test_case7_printable_replaces_chars_without_glyph_and_drops_controls():
    from moveeasy.infrastructure.pdf.reportlab_renderer import _ensure_fonts

    _ensure_fonts()
    assert printable("a\tb\x00c🍷d") == "a bc?d"
    assert printable("ñ¿¡€…") == "ñ¿¡€…"


@pytest.mark.parametrize("font", [REGULAR, BOLD])
def test_fonts_cover_every_character_the_domain_lets_through_or_renderer_replaces_it(font):
    from moveeasy.infrastructure.pdf.reportlab_renderer import _ensure_fonts, _glyphs

    _ensure_fonts()
    sample = "".join(chr(c) for c in range(0x20, 0x180))
    cleaned = printable(sample)
    assert all(ord(ch) in _glyphs[font] or ch == "?" for ch in cleaned)


# --- Metadatos y PDF (CA-10) --------------------------------------------------------------------


def test_ca10_pdf_has_title_language_and_embedded_fonts():
    reader = render([label()])
    assert reader.metadata.title == LABEL_TEXTS["doc_title"]
    assert reader.metadata.author == "MoveEasy"
    assert reader.trailer["/Root"]["/Lang"] == "es"
    fonts = reader.pages[0]["/Resources"]["/Font"]
    assert fonts
    # Los recursos por defecto de ReportLab (p. ej. Times-Roman del QR) no dibujan texto ni tienen
    # descriptor: cuenta lo que se usa de verdad, que son nuestras dos fuentes, embebidas.
    descriptors = [
        f.get_object()["/FontDescriptor"] for f in fonts.values() if "/FontDescriptor" in f
    ]
    assert len(descriptors) >= 2
    assert all("/FontFile2" in d for d in descriptors)


def test_ca10_text_is_selectable_not_rasterised():
    reader = render([label()])
    assert len(text_of(reader).strip()) > 20
    assert not reader.pages[0].images


def test_renderer_is_deterministic_for_the_same_input():
    first = ReportLabLabelRenderer().render([label()], LabelLayout.SHEET_A4)
    second = ReportLabLabelRenderer().render([label()], LabelLayout.SHEET_A4)
    assert first == second


def test_qr_encodes_only_the_opaque_reference_code(monkeypatch):
    from moveeasy.infrastructure.pdf import reportlab_renderer as module

    encoded: list[str] = []
    real = module.QrCodeWidget

    def spy(value, **kwargs):
        encoded.append(value)
        return real(value, **kwargs)

    monkeypatch.setattr(module, "QrCodeWidget", spy)
    labels = [label(7, 32, move="Datos Personales S.L.", room="Calle Mayor 5"), label(8, 32)]
    ReportLabLabelRenderer().render(labels, LabelLayout.SHEET_A4)
    assert encoded == ["ME-7K3Q-07", "ME-7K3Q-08"]  # nada de nombres, direcciones ni contenido


def test_render_does_not_write_any_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ReportLabLabelRenderer().render([label()], LabelLayout.SHEET_A4)
    assert list(tmp_path.iterdir()) == []


# --- Rendimiento (caso 3/12) --------------------------------------------------------------------


@pytest.mark.parametrize(("count", "pages"), [(1, 1), (8, 1), (9, 2), (200, 25)])
def test_pages_and_time_for_1_8_9_and_200_labels(count, pages):
    started = time.monotonic()
    reader = render([label(i + 1, count, fragile=i % 3 == 0) for i in range(count)])
    assert len(reader.pages) == pages
    assert time.monotonic() - started < 10
