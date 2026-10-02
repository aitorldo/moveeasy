"""Composition root: la ÚNICA selección de adaptadores por entorno (spec deployment, RN-3).

`domain` y `application` no conocen el entorno. En `dev` se usan fakes (sin red ni claves); en
`pro`, los adaptadores reales. `main.py` solo invoca `build_adapters` y reparte el resultado.
"""

import logging
from dataclasses import dataclass
from pathlib import Path

from moveeasy.application.ports import (
    CatalogRepository,
    ImageSanitizer,
    PackingRulesRepository,
    ReadinessProbe,
    VisionAnalyzer,
)
from moveeasy.infrastructure.catalog import (
    DEFAULT_CATALOG_PATH,
    CatalogLoadError,
    JsonCatalogRepository,
)
from moveeasy.infrastructure.config import ConfigurationError, Settings
from moveeasy.infrastructure.fake_vision import FakeVisionAnalyzer
from moveeasy.infrastructure.gemini_vision import GeminiVisionAnalyzer, create_gemini_client
from moveeasy.infrastructure.image_sanitizer import PillowImageSanitizer
from moveeasy.infrastructure.packing_rules import (
    DEFAULT_PACKING_RULES_PATH,
    JsonPackingRulesRepository,
    PackingRulesLoadError,
    ensure_rules_match_catalog,
)
from moveeasy.infrastructure.readiness import (
    CachedReadinessProbe,
    FakeReadinessProbe,
    PostgresReadinessProbe,
)


@dataclass(frozen=True)
class Adapters:
    catalog_repository: CatalogRepository
    packing_rules_repository: PackingRulesRepository
    image_sanitizer: ImageSanitizer
    vision_analyzer: VisionAnalyzer
    readiness_probe: ReadinessProbe


def _load_data(
    catalog_path: Path, packing_rules_path: Path
) -> tuple[JsonCatalogRepository, JsonPackingRulesRepository]:
    """Carga el catálogo y las reglas y comprueba que son coherentes entre sí.

    Si algo falla, la app no arranca. El motivo queda en el log (sin secretos ni contenido
    de los ficheros) antes de relanzar el error.
    """
    try:
        catalog_repository = JsonCatalogRepository(catalog_path)
        rules_repository = JsonPackingRulesRepository(packing_rules_path)
        ensure_rules_match_catalog(rules_repository.get_rules(), catalog_repository.get_catalog())
    except (CatalogLoadError, PackingRulesLoadError) as exc:
        logging.getLogger("moveeasy.startup").critical("startup_aborted: %s", exc)
        raise
    return catalog_repository, rules_repository


def _vision_analyzer(settings: Settings) -> VisionAnalyzer:
    if settings.app_env != "pro":
        return FakeVisionAnalyzer()
    key = settings.gemini_api_key
    if key is None:  # Settings ya lo exige en pro; defensa por si se construye a mano
        raise ConfigurationError("Configuración inválida: GEMINI_API_KEY: falta (obligatoria)")
    return GeminiVisionAnalyzer(
        create_gemini_client(key.get_secret_value()), settings.gemini_vision_model
    )


def _readiness_probe(settings: Settings) -> ReadinessProbe:
    # En pro DATABASE_URL es obligatoria. En dev sin BD configurada (p. ej. los tests) se usa
    # una sonda fake que siempre responde lista.
    if settings.database_url is None:
        return FakeReadinessProbe()
    # Con caché: /health/ready es público y no puede abrir una conexión por llamada (RN-14)
    return CachedReadinessProbe(PostgresReadinessProbe(settings.database_url.get_secret_value()))


def build_adapters(
    settings: Settings,
    *,
    catalog_path: Path | None = None,
    packing_rules_path: Path | None = None,
) -> Adapters:
    catalog_repository, rules_repository = _load_data(
        catalog_path or DEFAULT_CATALOG_PATH, packing_rules_path or DEFAULT_PACKING_RULES_PATH
    )
    return Adapters(
        catalog_repository=catalog_repository,
        packing_rules_repository=rules_repository,
        image_sanitizer=PillowImageSanitizer(),
        vision_analyzer=_vision_analyzer(settings),
        readiness_probe=_readiness_probe(settings),
    )
