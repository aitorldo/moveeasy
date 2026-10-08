"""Spec 08 §3, §5.1, §5.3, §5.4: contenido, numeración, saneado y código de referencia."""

import unicodedata
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from moveeasy.domain.box_allocation import BoxLine, PlanBox
from moveeasy.domain.enums import BoxSize, RoomType
from moveeasy.domain.labels import (
    CONTENT_KIND_LABELS,
    LabelContentPolicy,
    NumberedBox,
    number_plan_boxes,
    reference_code,
    sanitize_label_text,
)
from moveeasy.domain.plan_calculator import RoomPlan

MOVE_ID = UUID("12345678-1234-5678-1234-567812345678")


def line(label, qty=1, fragile=False, estimated=False):
    return BoxLine(
        item_id=None if estimated else str(uuid4()),
        label=label,
        quantity=qty,
        volume=Decimal("0.01"),
        estimated=estimated,
        provisional=False,
        fragile=fragile,
    )


def box(lines=(), size=BoxSize.MEDIANA, n=1, fragile=False, room="r1") -> PlanBox:
    return PlanBox(
        id=f"{room}-{size.value}-{n}",
        room_key=room,
        size=size,
        fragile=fragile,
        capacity=Decimal("0.05"),
        used_volume=Decimal("0.01"),
        lines=tuple(lines),
    )


def room_plan(key, boxes) -> RoomPlan:
    return RoomPlan(
        room_key=key,
        label=key,
        room_type=RoomType.SALON,
        boxes=tuple(boxes),
        outside=(),
        estimated_lines=(),
        boxes_by_size={},
        fragile_boxes=0,
        content_volume=Decimal(0),
        furniture_volume=Decimal(0),
        provisional_count=0,
        provisional_volume=Decimal(0),
    )


def build(b: PlanBox, *, number=7, total=32, room="Cocina", move="Mi mudanza", when=None):
    return LabelContentPolicy().build(
        NumberedBox(number, b.room_key, b),
        total=total,
        room_name=room,
        move_id=MOVE_ID,
        move_name=move,
        move_date=when,
    )


# --- Numeración (§5.1, caso 14) ---------------------------------------------------------------


def test_ca5_numbering_is_global_by_room_then_size_then_sequence():
    plan = [
        room_plan("a", [box(size=BoxSize.GRANDE, room="a"), box(size=BoxSize.PEQUENA, room="a")]),
        room_plan("b", [box(size=BoxSize.MEDIANA, n=2, room="b"), box(n=1, room="b")]),
    ]
    numbered = number_plan_boxes(plan)
    assert [(n.number, n.box.id) for n in numbered] == [
        (1, "a-pequena-1"),
        (2, "a-grande-1"),
        (3, "b-mediana-1"),
        (4, "b-mediana-2"),
    ]


def test_ca5_numbering_is_deterministic_regardless_of_box_order_in_input():
    boxes = [box(n=i, room="a") for i in (3, 1, 2)]
    first = number_plan_boxes([room_plan("a", boxes)])
    second = number_plan_boxes([room_plan("a", list(reversed(boxes)))])
    assert [n.box.id for n in first] == [n.box.id for n in second]


def test_case14_number_and_total_are_kept_when_building_a_single_label():
    label = build(box(), number=7, total=32)
    assert (label.number, label.total) == (7, 32)


# --- Contenido (§3 campo 4, casos 4, 5, 8) ------------------------------------------------------


def test_ca2_label_carries_room_size_reference_and_footer():
    label = build(
        box(size=BoxSize.GRANDE), room="Cocina", move="Piso nuevo", when=date(2026, 11, 1)
    )
    assert label.room_name == "Cocina"
    assert label.size is BoxSize.GRANDE
    assert label.move_name == "Piso nuevo"
    assert label.move_date == date(2026, 11, 1)
    assert label.reference_code == reference_code(MOVE_ID, 7)


def test_case16_absent_move_date_is_none():
    assert build(box(), when=None).move_date is None


def test_case4_box_without_lines_has_no_lines_and_nothing_hidden():
    label = build(box([]))
    assert label.lines == () and label.hidden_count == 0


def test_case5_more_than_eight_lines_are_summarised():
    label = build(box([line(f"objeto {i:02d}", qty=1) for i in range(12)]))
    assert len(label.lines) == 8
    assert label.hidden_count == 4


def test_case5_exactly_eight_lines_hide_nothing():
    label = build(box([line(f"o{i}") for i in range(8)]))
    assert (len(label.lines), label.hidden_count) == (8, 0)


def test_lines_are_ordered_fragile_first_then_quantity_desc_then_name():
    label = build(
        box(
            [
                line("zapatos", qty=5),
                line("copas", qty=2, fragile=True),
                line("platos", qty=5),
                line("jarrón", qty=1, fragile=True),
            ]
        )
    )
    assert [ln.text for ln in label.lines] == ["copas", "jarrón", "platos", "zapatos"]


def test_case8_single_fragile_item_among_many_is_marked_and_visible():
    lines = [line(f"normal {i:02d}", qty=3) for i in range(20)] + [line("florero", fragile=True)]
    label = build(box(lines, fragile=True))
    assert label.is_fragile is True
    assert label.lines[0].text == "florero" and label.lines[0].fragile


def test_ca3_non_fragile_box_is_not_marked():
    assert build(box([line("libros", qty=9)])).is_fragile is False


def test_ca3_box_is_fragile_when_any_line_is_fragile_even_if_flag_is_off():
    assert build(box([line("copa", fragile=True)], fragile=False)).is_fragile is True


def test_estimated_lines_use_spanish_label_and_have_no_quantity():
    label = build(box([line("electronica", estimated=True)]))
    only = label.lines[0]
    assert (only.text, only.quantity, only.estimated) == ("Electrónica", None, True)


def test_every_content_kind_has_a_spanish_label():
    from moveeasy.domain.enums import ContentKind

    assert set(CONTENT_KIND_LABELS) == set(ContentKind)


def test_unknown_estimated_label_is_sanitised_as_untrusted_text():
    label = build(box([line("<b>raro</b>", estimated=True)]))
    assert label.lines[0].text == "<b>raro</b>"  # texto literal: el escape es cosa del renderer


def test_case9_label_has_no_weight_or_notes_fields():
    assert not hasattr(build(box()), "weight_kg")
    assert not hasattr(build(box()), "notes")


# --- Saneado (§5.3, casos 6 y 7) ----------------------------------------------------------------


def test_case6_control_characters_and_newlines_are_removed_or_become_spaces():
    assert sanitize_label_text("a\x00b\nc\td\x1b[31m", 50) == "ab c d[31m"


def test_case6_spanish_characters_survive():
    text = "¿Cañón pequeño? ¡Último piñón! àéíóú ü"
    assert sanitize_label_text(text, 80) == text


def test_case6_text_is_normalised_to_nfc():
    decomposed = unicodedata.normalize("NFD", "camión")
    assert sanitize_label_text(decomposed, 20) == unicodedata.normalize("NFC", "camión")


def test_case6_markup_and_percent_are_kept_literal():
    assert sanitize_label_text('<b>"x"</b> & 100%', 50) == '<b>"x"</b> & 100%'


def test_case6_300_char_text_is_truncated_with_ellipsis():
    out = sanitize_label_text("ñ" * 300, 60)
    assert len(out) == 60 and out.endswith("…")


def test_case7_emojis_and_unsupported_chars_become_a_single_question_mark():
    assert sanitize_label_text("copa 🍷 y 漢字", 50) == "copa ? y ?"
    assert sanitize_label_text("👨‍👩‍👧", 10) == "?"  # secuencia ZWJ: sin caracteres de formato


def test_case7_never_raises_on_hostile_input():
    hostile = "𐏿‮\u0000﻿" + "x" * 5 + "\U0010ffff"
    assert isinstance(sanitize_label_text(hostile, 30), str)


def test_whitespace_is_collapsed_and_stripped():
    assert sanitize_label_text("  a   b \n\n c  ", 20) == "a b c"


def test_long_names_in_labels_are_truncated_to_the_field_limit():
    label = build(box([line("x" * 300)]), room="r" * 300, move="m" * 300)
    assert len(label.lines[0].text) <= 60
    assert len(label.room_name) <= 30 and len(label.move_name) <= 40


# --- Código de referencia (§5.4) ----------------------------------------------------------------


def test_reference_code_is_deterministic_and_well_formed():
    code = reference_code(MOVE_ID, 7)
    assert code == reference_code(MOVE_ID, 7)
    assert code.startswith("ME-") and code.endswith("-07")
    assert len(code.split("-")[1]) == 4


def test_reference_code_differs_between_moves_and_does_not_leak_the_id():
    other = reference_code(uuid4(), 7)
    assert other != reference_code(MOVE_ID, 7)
    assert str(MOVE_ID) not in reference_code(MOVE_ID, 7)


def test_reference_code_uses_unambiguous_alphabet():
    for _ in range(200):
        short = reference_code(uuid4(), 1).split("-")[1]
        assert not set(short) & set("01ILO")
