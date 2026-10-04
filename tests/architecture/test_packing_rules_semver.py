"""Spec 06 RN-19 / spec 02 §15: las reglas de embalaje no cambian sin subir el semver.

`data/packing_rules.lock.json` guarda el semver y el hash de contenido de la ÚLTIMA versión
publicada. Se regenera con `python -m moveeasy.interfaces.cli.packing_rules_lock` (a propósito:
un cambio de reglas debe ser deliberado y revisado en el PR). Mismo guardarraíl que el catálogo.
"""

import json
from pathlib import Path

from moveeasy.domain.packing import PackingRules
from moveeasy.infrastructure.packing_rules import (
    DEFAULT_PACKING_RULES_PATH,
    JsonPackingRulesRepository,
)

LOCK_PATH = Path(DEFAULT_PACKING_RULES_PATH).with_name("packing_rules.lock.json")


def _semver(version: str) -> tuple[int, int, int]:
    major, minor, patch = (int(p) for p in version.split("."))
    return major, minor, patch


def _load() -> tuple[PackingRules, dict]:
    return (
        JsonPackingRulesRepository(DEFAULT_PACKING_RULES_PATH).get_rules(),
        json.loads(LOCK_PATH.read_text(encoding="utf-8")),
    )


def test_packing_rules_content_change_requires_semver_bump():
    rules, lock = _load()
    if rules.content_hash != lock["content_hash"]:
        assert _semver(rules.version) > _semver(lock["version"]), (
            "El contenido de data/packing_rules.json ha cambiado pero el semver sigue en "
            f"{rules.version} (último publicado: {lock['version']}). Sube `version` en las reglas "
            "y regenera el lock con: python -m moveeasy.interfaces.cli.packing_rules_lock"
        )


def test_packing_rules_lock_is_in_sync_with_the_rules():
    rules, lock = _load()
    assert (rules.version, rules.content_hash) == (lock["version"], lock["content_hash"]), (
        "data/packing_rules.lock.json no coincide con las reglas. Si el cambio es intencionado "
        "y ya subiste el semver, regéneralo con: "
        "python -m moveeasy.interfaces.cli.packing_rules_lock"
    )


def test_lock_file_only_holds_version_and_hash():
    _, lock = _load()
    assert set(lock) == {"version", "content_hash"} and len(lock["content_hash"]) == 64


def test_content_hash_ignores_the_version_and_changes_with_any_coefficient():
    from dataclasses import replace
    from decimal import Decimal

    from tests.unit.domain.conftest import build_rules, with_material

    base = build_rules()
    assert replace(base, version="9.9.9").content_hash == base.content_hash
    assert replace(base, fill_factor=Decimal("0.80")).content_hash != base.content_hash
    changed = build_rules(material_rules=with_material(cinta_boxes_per_roll=Decimal("20")))
    assert changed.content_hash != base.content_hash
