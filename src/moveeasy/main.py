from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from moveeasy.infrastructure.config import Settings, get_settings
from moveeasy.infrastructure.logging import configure_logging
from moveeasy.interfaces.api.errors import unhandled_exception_handler
from moveeasy.interfaces.api.routers import health
from moveeasy.interfaces.api.security import security_headers_middleware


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

    app.middleware("http")(security_headers_middleware)
    if settings.allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.allowed_origins,
            allow_methods=["GET"],
            allow_headers=["Authorization", "Content-Type"],
        )
    app.add_exception_handler(Exception, unhandled_exception_handler)
    app.include_router(health.router)
    return app


app = create_app()
