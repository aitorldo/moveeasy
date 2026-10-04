"""Regenera `data/packing_rules.lock.json` (semver + hash de contenido de las reglas publicadas).

    python -m moveeasy.interfaces.cli.packing_rules_lock

Hazlo SOLO tras subir `version` en `data/packing_rules.json`: el test de arquitectura
`test_packing_rules_semver` exige que un cambio de contenido vaya con un semver mayor.
"""

import json
import sys
from pathlib import Path

from moveeasy.infrastructure.packing_rules import (
    DEFAULT_PACKING_RULES_PATH,
    JsonPackingRulesRepository,
    PackingRulesLoadError,
)

LOCK_PATH = Path(DEFAULT_PACKING_RULES_PATH).with_name("packing_rules.lock.json")


def main() -> int:
    try:
        rules = JsonPackingRulesRepository(DEFAULT_PACKING_RULES_PATH).get_rules()
    except PackingRulesLoadError as exc:
        print(f"Reglas inválidas: {exc}", file=sys.stderr)
        return 1
    lock = {"version": rules.version, "content_hash": rules.content_hash}
    LOCK_PATH.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    print(f"{LOCK_PATH.name}: {rules.version} {rules.content_hash}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
