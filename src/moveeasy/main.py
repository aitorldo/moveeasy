from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from moveeasy.application.errors import VisionProviderUnavailableError
from moveeasy.application.ports import VisionAnalyzer
from moveeasy.infrastructure.catalog import JsonCatalogRepository
from moveeasy.infrastructure.config import Settings, get_settings
from moveeasy.infrastructure.gemini_vision import GeminiVisionAnalyzer, create_gemini_client
from moveeasy.infrastructure.image_sanitizer import PillowImageSanitizer
from moveeasy.infrastructure.lazy_vision import LazyVisionAnalyzer
from moveeasy.infrastructure.logging import configure_logging
from moveeasy.interfaces.api.errors import register_exception_handlers
from moveeasy.interfaces.api.limits import AnalyzeGuardMiddleware
from moveeasy.interfaces.api.routers import health, rooms
from moveeasy.interfaces.api.security import security_headers_middleware

ANALYZE_PATH = "/api/v1/rooms/analyze"


def _build_vision_analyzer(settings: Settings) -> VisionAnalyzer:
    if settings.gemini_api_key is None:
        raise VisionProviderUnavailableError("gemini_api_key_not_configured")
    client = create_gemini_client(settings.gemini_api_key.get_secret_value())
    return GeminiVisionAnalyzer(client, settings.gemini_vision_model)


def create_app(settings: Settings | None = None) -> FastAPI:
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

    # Wiring de la spec 01. El catálogo se carga ya: si es inválido, la app no arranca.
    app.state.catalog_repository = JsonCatalogRepository()
    app.state.image_sanitizer = PillowImageSanitizer()
    app.state.vision_analyzer = LazyVisionAnalyzer(lambda: _build_vision_analyzer(settings))

    # Orden: lo último que se añade es lo más externo. La guardia va dentro de las cabeceras
    # de seguridad y de CORS, para que sus 413/429 también las lleven.
    app.add_middleware(
        AnalyzeGuardMiddleware,
        path=ANALYZE_PATH,
        max_body_bytes=settings.max_body_bytes,
        rate_limit=settings.rate_limit_analyze,
        trusted_proxy_hops=settings.trusted_proxy_hops,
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
    return app


app = create_app()
