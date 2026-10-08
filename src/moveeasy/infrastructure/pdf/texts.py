"""Textos FIJOS del PDF de etiquetas (spec 08 §4): una única tabla, lista para internacionalizar.
Ningún texto visible del renderer vive fuera de este fichero."""

from moveeasy.domain.enums import BoxSize

LANGUAGE = "es"  # idioma del documento (metadatos del PDF, CA-10)

LABEL_TEXTS: dict[str, str] = {
    "doc_title": "MoveEasy - Etiquetas de cajas",
    "doc_subject": "Etiquetas imprimibles para las cajas de una mudanza",
    "doc_author": "MoveEasy",
    "fragile": "FRÁGIL",
    "this_side_up": "ESTE LADO ARRIBA",
    "this_side_up_1": "ESTE LADO",
    "this_side_up_2": "ARRIBA",
    "mixed_contents": "Contenido variado",
    "estimated_suffix": " (estimado)",
    "more_one": "+ 1 objeto más (ver app)",
    "more_many": "+ {n} objetos más (ver app)",
    "number_format": "{number:02d} / {total}",
    "quantity_format": "{quantity} × {text}",
    "room_and_size": "{room} · {size}",
    "footer_with_date": "{move} · {date}",
    "footer_without_date": "{move}",
    "date_format": "%d/%m/%Y",
}

SIZE_NAMES: dict[BoxSize, str] = {
    BoxSize.PEQUENA: "Pequeña",
    BoxSize.MEDIANA: "Mediana",
    BoxSize.GRANDE: "Grande",
}
