"""Los ids de ayuda del frontend y el catálogo `data/field_help.json` no pueden divergir (07a §9).

Un `data-help-id`/`helpId` sin entrada en el catálogo dejaría al asistente sin contexto del campo, y
una entrada sin campo en pantalla es ayuda muerta. Se compara por texto (sin ejecutar el frontend).
"""

import re
from pathlib import Path

from moveeasy.infrastructure.field_help import DEFAULT_FIELD_HELP_PATH, JsonFieldHelpCatalog

FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"
USED = re.compile(r'(?:data-help-id|helpId)="([a-z][a-z0-9_]*)"')


def frontend_ids() -> set[str]:
    ids: set[str] = set()
    for path in FRONTEND.rglob("*.tsx"):
        if ".test." in path.name or "assistant" in path.parts:
            continue
        ids.update(USED.findall(path.read_text("utf-8")))
    return ids


def catalog_ids() -> set[str]:
    catalog = JsonFieldHelpCatalog(DEFAULT_FIELD_HELP_PATH)
    return {field for fields in catalog.known_routes().values() for field in fields}


def test_every_help_id_in_the_frontend_exists_in_the_catalog():
    assert frontend_ids() - catalog_ids() == set()


def test_every_catalog_field_is_marked_on_a_screen():
    assert catalog_ids() - frontend_ids() == set()
