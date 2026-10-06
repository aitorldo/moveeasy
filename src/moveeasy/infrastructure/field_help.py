"""Catálogo de ayuda de campos (spec 07a §9): `data/field_help.json`, validado al cargar.

Es contenido de producto (RN-07): el asistente lo reformula pero no puede contradecirlo. Esquema
estricto: claves desconocidas, ids repetidos en una ruta, rutas mal formadas o textos vacíos o
demasiado largos hacen fallar el arranque con un mensaje que nombra la ruta y el campo.
"""

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from moveeasy.application.assistant.ports import FieldHelpCatalog
from moveeasy.domain.assistant import FieldHelp

DEFAULT_FIELD_HELP_PATH = Path(__file__).resolve().parents[3] / "data" / "field_help.json"
_ROUTE = re.compile(r"/(?:[A-Za-z0-9\[\]-]+(?:/[A-Za-z0-9\[\]-]+)*)?")
_FIELD_ID = re.compile(r"[a-z][a-z0-9_]{0,63}")
_VERSION = re.compile(r"\d+\.\d+\.\d+")
MAX_LABEL, MAX_DESCRIPTION, MAX_ITEM, MAX_ITEMS = 80, 700, 160, 5


class FieldHelpLoadError(Exception):
    """El catálogo de ayudas es inválido. El mensaje nombra la ruta y el campo."""


def _check_keys(where: str, data: Mapping[str, Any], allowed: set[str]) -> None:
    extra = set(data) - allowed
    if extra:
        raise FieldHelpLoadError(f"{where}: claves no admitidas {sorted(extra)}")
    missing = allowed - set(data)
    if missing:
        raise FieldHelpLoadError(f"{where}: faltan {sorted(missing)}")


def _texts(where: str, value: Any) -> tuple[str, ...]:
    if not isinstance(value, list) or len(value) > MAX_ITEMS:
        raise FieldHelpLoadError(f"{where}: debe ser una lista de hasta {MAX_ITEMS} textos")
    for item in value:
        if not isinstance(item, str) or not item.strip() or len(item) > MAX_ITEM:
            raise FieldHelpLoadError(f"{where}: cada texto debe ser no vacío y de ≤ {MAX_ITEM}")
    return tuple(value)


def _field(route: str, raw: Any) -> FieldHelp:
    if not isinstance(raw, dict):
        raise FieldHelpLoadError(f"{route}: cada campo debe ser un objeto")
    where = f"{route} / {raw.get('field_id', '?')}"
    _check_keys(where, raw, {"field_id", "label", "description", "examples", "common_mistakes"})
    field_id, label, description = raw["field_id"], raw["label"], raw["description"]
    if not isinstance(field_id, str) or not _FIELD_ID.fullmatch(field_id):
        raise FieldHelpLoadError(f"{where}: field_id inválido")
    for name, value, limit in (
        ("label", label, MAX_LABEL),
        ("description", description, MAX_DESCRIPTION),
    ):
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise FieldHelpLoadError(f"{where}: {name} debe ser un texto no vacío de ≤ {limit}")
    return FieldHelp(
        field_id,
        route,
        label,
        description,
        _texts(f"{where}: examples", raw["examples"]),
        _texts(f"{where}: common_mistakes", raw["common_mistakes"]),
    )


class JsonFieldHelpCatalog(FieldHelpCatalog):
    def __init__(self, path: Path = DEFAULT_FIELD_HELP_PATH) -> None:
        try:
            data = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError) as exc:
            raise FieldHelpLoadError(
                f"no se puede leer el catálogo de ayudas ({type(exc).__name__})"
            ) from None
        if not isinstance(data, dict):
            raise FieldHelpLoadError("el catálogo debe ser un objeto")
        _check_keys("catálogo", data, {"version", "routes"})
        if not isinstance(data["version"], str) or not _VERSION.fullmatch(data["version"]):
            raise FieldHelpLoadError("catálogo: version debe ser semver (x.y.z)")
        routes = data["routes"]
        if not isinstance(routes, dict) or not routes:
            raise FieldHelpLoadError("catálogo: routes no puede estar vacío")
        self.version: str = data["version"]
        self._fields: dict[str, dict[str, FieldHelp]] = {}
        for route, body in routes.items():
            if not _ROUTE.fullmatch(route):
                raise FieldHelpLoadError(f"{route}: ruta mal formada")
            if not isinstance(body, dict):
                raise FieldHelpLoadError(f"{route}: debe ser un objeto")
            _check_keys(route, body, {"fields"})
            fields: dict[str, FieldHelp] = {}
            for raw in body["fields"]:
                help_ = _field(route, raw)
                if help_.field_id in fields:
                    raise FieldHelpLoadError(f"{route}: field_id repetido «{help_.field_id}»")
                fields[help_.field_id] = help_
            self._fields[route] = fields

    def get(self, route: str, field_id: str) -> FieldHelp | None:
        return self._fields.get(route, {}).get(field_id)

    def list_for_route(self, route: str) -> tuple[FieldHelp, ...]:
        return tuple(self._fields.get(route, {}).values())

    def known_routes(self) -> Mapping[str, frozenset[str]]:
        return {route: frozenset(fields) for route, fields in self._fields.items()}
