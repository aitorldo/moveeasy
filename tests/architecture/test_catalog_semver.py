"""CA-12 / spec 06 §6: el contenido del catálogo no cambia sin subir el semver.

`data/volume_catalog.lock.json` guarda el semver y el hash de contenido de la ÚLTIMA versión
publicada. Se regenera con `python -m moveeasy.interfaces.cli.catalog_lock` (a propósito: un cambio
de catálogo debe ser deliberado y revisado en el PR).
"""

import json
from pathlib import Path

from moveeasy.domain.catalog import Catalog
from moveeasy.infrastructure.catalog import DEFAULT_CATALOG_PATH, JsonCatalogRepository

LOCK_PATH = Path(DEFAULT_CATALOG_PATH).with_name("volume_catalog.lock.json")


def _semver(version: str) -> tuple[int, int, int]:
    major, minor, patch = (int(p) for p in version.split("."))
    return major, minor, patch


def _load() -> tuple[Catalog, dict]:
    return (
        JsonCatalogRepository(DEFAULT_CATALOG_PATH).get_catalog(),
        json.loads(LOCK_PATH.read_text(encoding="utf-8")),
    )


def test_catalog_content_change_requires_semver_bump():
    catalog, lock = _load()
    if catalog.content_hash != lock["content_hash"]:
        assert _semver(catalog.version) > _semver(lock["version"]), (
            "El contenido de data/volume_catalog.json ha cambiado pero el semver sigue en "
            f"{catalog.version} (último publicado: {lock['version']}). Sube `version` en el "
            "catálogo y regenera el lock con: python -m moveeasy.interfaces.cli.catalog_lock"
        )


def test_catalog_lock_is_in_sync_with_the_catalog():
    catalog, lock = _load()
    assert (catalog.version, catalog.content_hash) == (lock["version"], lock["content_hash"]), (
        "data/volume_catalog.lock.json no coincide con el catálogo. Si el cambio es "
        "intencionado y ya subiste el semver, regenéralo con: "
        "python -m moveeasy.interfaces.cli.catalog_lock"
    )


def test_lock_file_only_holds_version_and_hash():
    _, lock = _load()
    assert set(lock) == {"version", "content_hash"}
    assert len(lock["content_hash"]) == 64
