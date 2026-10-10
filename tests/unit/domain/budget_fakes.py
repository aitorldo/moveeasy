"""Tarifario FICTICIO para los tests de la spec 11 (AC-11). Ningún importe es real: los datos
viven en `tests/data/budget/tariff.fictitious.json`, `synthetic` y con fuentes que lo dicen."""

import copy
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from moveeasy.domain.budget_tariff import Tariff, parse_tariff

FICTITIOUS_PATH = Path(__file__).resolve().parents[2] / "data" / "budget" / "tariff.fictitious.json"
TODAY = date(2026, 10, 12)


def ranged_raw() -> dict[str, Any]:
    """Tarifario ficticio con rangos (min < typical < max)."""
    return copy.deepcopy(json.loads(FICTITIOUS_PATH.read_text("utf-8"), parse_float=Decimal))


def ranged_tariff() -> Tariff:
    return parse_tariff(ranged_raw(), TODAY)


def _collapse(node: Any) -> None:
    """min = max = typical en todo precio (rangos de un solo valor)."""
    if isinstance(node, dict):
        if {"min", "typical", "max"} <= set(node):
            node["min"] = node["max"] = node["typical"]
        for value in node.values():
            _collapse(value)
    elif isinstance(node, list):
        for value in node:
            _collapse(value)


def flat_raw() -> dict[str, Any]:
    """Tarifario ficticio SIN rangos y SIN incertidumbre de volumen: el del Anexo C de la spec."""
    raw = ranged_raw()
    _collapse(raw)
    raw["params"]["volume_uncertainty_pct"] = 0
    b150 = raw["params"]["company"]["per_band"]["b150"]
    for key, value in (("min_job", 300), ("fixed", 100), ("per_m3", 20)):
        b150[key].update({"min": value, "typical": value, "max": value})
    company = raw["params"]["company"]
    for key, value in (
        ("packing_per_m3", 12),
        ("assembly_per_m3", 8),
        ("stairs_per_floor_per_m3", 1.5),
    ):
        company[key].update({"min": value, "typical": value, "max": value})
    raw["params"]["zones"] = {
        "default": {"min": 1, "typical": 1, "max": 1},
        "by_province": {},
    }
    return raw


def flat_tariff() -> Tariff:
    return parse_tariff(flat_raw(), TODAY)
