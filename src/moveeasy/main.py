import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from moveeasy.application.errors import VisionProviderUnavailableError
from moveeasy.application.ports import VisionAnalyzer
from moveeasy.infrastructure.catalog import (
    DEFAULT_CATALOG_PATH,
    CatalogLoadError,
    JsonCatalogRepository,
)
from moveeasy.infrastructure.config import Settings, get_settings
from moveeasy.infrastructure.gemini_vision import GeminiVisionAnalyzer, create_gemini_client
from moveeasy.infrastructure.image_sanitizer import PillowImageSanitizer
from moveeasy.infrastructure.lazy_vision import LazyVisionAnalyzer
from moveeasy.infrastructure.logging import configure_logging
from moveeasy.infrastructure.packing_rules import (
    DEFAULT_PACKING_RULES_PATH,
    JsonPackingRulesRepository,
    PackingRulesLoadError,
    ensure_rules_match_catalog,
)
from moveeasy.interfaces.api.errors import PAYLOAD_TOO_LARGE, register_exception_handlers
from moveeasy.interfaces.api.limits import RequestGuardMiddleware
from moveeasy.interfaces.api.routers import health, packing, rooms
from moveeasy.interfaces.api.security import security_headers_middleware

ANALYZE_PATH = "/api/v1/rooms/analyze"
PACKING_PATH = "/api/v1/packing/estimate"


def _build_vision_analyzer(settings: Settings) -> VisionAnalyzer:
    if settings.gemini_api_key is None:
        raise VisionProviderUnavailableError("gemini_api_key_not_configured")
    client = create_gemini_client(settings.gemini_api_key.get_secret_value())
    return GeminiVisionAnalyzer(client, settings.gemini_vision_model)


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


def create_app(
    settings: Settings | None = None,
    *,
    catalog_path: Path | None = None,
    packing_rules_path: Path | None = None,
) -> FastAPI:
    """Composition root: aquí se cablean configuración, middlewares y routers."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    prod = settings.app_env == "production"
    app = FastAPI(
        title="MoveEasy",
        version=settings.app_version,
        docs_url=None if prod else "/docs",
        redoc_url=None if prod else "/redoc",
        openapi_url=None if prod else "/openapi.json",
    )
    app.dependency_overrides[get_settings] = lambda: settings

    # Wiring de las specs 01 y 02. Catálogo y reglas se cargan ya: si son inválidos o
    # incoherentes entre sí, la app no arranca.
    catalog_repository, rules_repository = _load_data(
        catalog_path or DEFAULT_CATALOG_PATH, packing_rules_path or DEFAULT_PACKING_RULES_PATH
    )
    app.state.catalog_repository = catalog_repository
    app.state.packing_rules_repository = rules_repository
    app.state.image_sanitizer = PillowImageSanitizer()
    app.state.vision_analyzer = LazyVisionAnalyzer(lambda: _build_vision_analyzer(settings))

    # Orden: lo último que se añade es lo más externo. La guardia va dentro de las cabeceras
    # de seguridad y de CORS, para que sus 413/429 también las lleven.
    app.add_middleware(
        RequestGuardMiddleware,
        path=ANALYZE_PATH,
        max_body_bytes=settings.max_body_bytes,
        rate_limit=settings.rate_limit_analyze,
        trusted_proxy_hops=settings.trusted_proxy_hops,
    )
    app.add_middleware(  # contador propio: el cupo de packing es independiente del de análisis
        RequestGuardMiddleware,
        path=PACKING_PATH,
        max_body_bytes=settings.max_body_bytes_packing,
        rate_limit=settings.rate_limit_packing,
        trusted_proxy_hops=settings.trusted_proxy_hops,
        too_large_error=PAYLOAD_TOO_LARGE,
    )
    app.middleware("http")(security_headers_middleware)
    if settings.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.allowed_origins,
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type"],
        )
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(rooms.router)
    app.include_router(packing.router)
    return app


app = create_app()
