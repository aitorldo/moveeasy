"""Regenera `data/volume_catalog.lock.json` (semver + hash de contenido del catálogo publicado).

    python -m moveeasy.interfaces.cli.catalog_lock

Hazlo SOLO tras subir `version` en `data/volume_catalog.json`: el test de arquitectura
`test_catalog_semver` exige que un cambio de contenido vaya acompañado de un semver mayor.
"""

import json
import sys
from pathlib import Path

from moveeasy.infrastructure.catalog import (
    DEFAULT_CATALOG_PATH,
    CatalogLoadError,
    JsonCatalogRepository,
)

LOCK_PATH = Path(DEFAULT_CATALOG_PATH).with_name("volume_catalog.lock.json")


def main() -> int:
    try:
        catalog = JsonCatalogRepository(DEFAULT_CATALOG_PATH).get_catalog()
    except CatalogLoadError as exc:
        print(f"Catálogo inválido: {exc}", file=sys.stderr)
        return 1
    lock = {"version": catalog.version, "content_hash": catalog.content_hash}
    LOCK_PATH.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    print(f"{LOCK_PATH.name}: {catalog.version} {catalog.content_hash}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
