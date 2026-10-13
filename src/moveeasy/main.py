import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from moveeasy.domain.registration import registration_allowed
from moveeasy.infrastructure.config import ConfigurationError, Settings, get_settings
from moveeasy.infrastructure.logging import configure_logging
from moveeasy.interfaces.api.composition import build_adapters
from moveeasy.interfaces.api.errors import PAYLOAD_TOO_LARGE, register_exception_handlers
from moveeasy.interfaces.api.limits import RegistrationModeGuard, RequestGuardMiddleware
from moveeasy.interfaces.api.origins import DEV_ORIGIN_REGEX
from moveeasy.interfaces.api.rate_limiting import FailureThrottle, HitLimiter
from moveeasy.interfaces.api.routers import (
    assistant,
    auth,
    budget,
    catalog,
    config,
    health,
    inventory_rooms,
    items,
    moves,
    packing,
    planner,
    profile,
    rooms,
    users,
)
from moveeasy.interfaces.api.security import security_headers_middleware
from moveeasy.interfaces.api.security_log import SecurityLog

AUTH_PREFIX = "/api/v1/auth"
ANALYZE_PATH = "/api/v1/rooms/analyze"
PACKING_PATH = "/api/v1/packing/estimate"
ASSISTANT_CHAT_PATH = "/api/v1/assistant/chat"
# Escrituras del inventario (spec 06): /moves..., /rooms/{id}... e /items/{id}, salvo el análisis
INVENTORY_WRITE_PATHS = r"/api/v1/(?:moves|rooms|items)(?:/(?!analyze$).*)?"


def _assistant_max_body_bytes(settings: Settings) -> int:
    """Cota del cuerpo del chat: turnos × caracteres × 4 bytes (UTF-8) más margen de JSON."""
    return (
        settings.assistant_max_history_messages * settings.assistant_max_message_chars * 4
        + 16 * 1024
    )


def _log_registration_mode(settings: Settings) -> None:
    """Una línea con el modo activo (spec 03c §4) y avisos de configuración. Sin secretos."""
    log = logging.getLogger("moveeasy.startup")
    log.info(
        "registro: modo=%s captcha=%s",
        settings.registration_mode.value,
        settings.captcha_provider,
    )
    if settings.registration_without_captcha:
        log.warning("registro abierto SIN captcha (solo dev): cualquiera puede crear cuentas")
    if settings.captcha_provider == "turnstile" and not settings.captcha_allowed_hostnames:
        log.warning("CAPTCHA_ALLOWED_HOSTNAMES vacío: no se comprueba el hostname del captcha")


def create_app(
    settings: Settings | None = None,
    *,
    catalog_path: Path | None = None,
    packing_rules_path: Path | None = None,
) -> FastAPI:
    """Construye la app: configuración, middlewares y routers.

    Los adaptadores (fake o reales) los elige `interfaces/api/composition.py`; aquí solo se
    reparten. El entorno decide además /docs, CORS y el formato de log.
    """
    settings = settings or get_settings()
    pro = settings.app_env == "pro"
    configure_logging(settings.effective_log_level, json_format=pro)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await adapters.dispose()  # cierra el motor de BD

    app = FastAPI(
        lifespan=lifespan,
        title="MoveEasy",
        version=settings.app_version,
        docs_url=None if pro else "/docs",
        redoc_url=None if pro else "/redoc",
        openapi_url=None if pro else "/openapi.json",
    )
    app.dependency_overrides[get_settings] = lambda: settings

    # Catálogo y reglas se cargan ya: si son inválidos o incoherentes entre sí, no arranca.
    adapters = build_adapters(
        settings, catalog_path=catalog_path, packing_rules_path=packing_rules_path
    )
    app.state.catalog_repository = adapters.catalog_repository
    app.state.packing_rules_repository = adapters.packing_rules_repository
    app.state.image_sanitizer = adapters.image_sanitizer
    app.state.vision_analyzer = adapters.vision_analyzer
    app.state.readiness_probe = adapters.readiness_probe
    app.state.clock = adapters.clock
    app.state.id_generator = adapters.id_generator
    app.state.password_hasher = adapters.password_hasher
    app.state.token_service = adapters.token_service
    app.state.user_repository = adapters.user_repository
    app.state.refresh_token_repository = adapters.refresh_token_repository
    app.state.usage_quota_repository = adapters.usage_quota_repository
    app.state.session_issuer = adapters.session_issuer
    app.state.move_repository = adapters.move_repository
    app.state.room_repository = adapters.room_repository
    app.state.item_repository = adapters.item_repository
    app.state.label_renderer = adapters.label_renderer
    app.state.planner_repository = adapters.planner_repository
    app.state.checklist_repository = adapters.checklist_repository
    app.state.task_catalog = adapters.task_catalog
    app.state.plan_facts_provider = adapters.plan_facts_provider
    app.state.budget_inputs_repository = adapters.budget_inputs_repository
    app.state.tariff_provider = adapters.tariff_provider
    app.state.municipality_catalog = adapters.municipality_catalog
    app.state.plan_summary_provider = adapters.plan_summary_provider
    app.state.assistant_factory = adapters.assistant_factory
    app.state.feedback_repository = adapters.feedback_repository
    app.state.field_help_catalog = adapters.field_help_catalog
    app.state.registration_settings = adapters.registration_settings
    app.state.captcha_verifier = adapters.captcha_verifier
    app.state.dispose = adapters.dispose
    # Límites y registro de seguridad (spec 03). En memoria por instancia: riesgo aceptado.
    app.state.login_email_throttle = FailureThrottle(settings.rate_limit_login)
    app.state.login_ip_throttle = FailureThrottle(settings.rate_limit_login_ip)
    # Adivinar la contraseña al borrar la cuenta cuenta como un fallo de login (por usuario)
    app.state.delete_account_throttle = FailureThrottle(settings.rate_limit_login)
    # Registro: además del límite por IP (guarda), un cupo por email normalizado y hasheado
    app.state.register_email_limiter = HitLimiter(settings.rate_limit_register)
    app.state.analyze_user_limiter = HitLimiter(settings.rate_limit_analyze_user)
    app.state.write_user_limiter = HitLimiter(settings.rate_limit_write_user)  # RN-13
    app.state.box_labels_limiter = HitLimiter(settings.rate_limit_box_labels)  # spec 08 §5.5
    app.state.planner_write_limiter = HitLimiter(settings.rate_limit_planner_write)  # spec 09
    app.state.planner_regenerate_limiter = HitLimiter(settings.rate_limit_planner_regenerate)
    app.state.budget_limiter = HitLimiter(settings.rate_limit_budget)  # spec 11: lee el plan
    app.state.municipalities_limiter = HitLimiter(settings.rate_limit_municipalities)
    # Chat: por usuario y minuto (07a RN-17), contador propio
    app.state.assistant_user_limiter = HitLimiter(
        f"{settings.assistant_rate_limit_per_minute}/minute"
    )
    secret = settings.jwt_secret
    if secret is None:  # Settings lo garantiza (en dev, efímero); defensa
        raise ConfigurationError("Configuración inválida: JWT_SECRET: falta (obligatoria)")
    app.state.security_log = SecurityLog(secret.get_secret_value())
    _log_registration_mode(settings)

    # Orden: lo último que se añade es lo más externo. La guardia va dentro de las cabeceras
    # de seguridad y de CORS, para que sus 413/429 también las lleven.
    app.add_middleware(
        RequestGuardMiddleware,
        path=ANALYZE_PATH,
        max_body_bytes=settings.max_body_bytes,
        rate_limit=settings.rate_limit_analyze,
        trusted_proxy_hops=settings.trusted_proxy_hops,
    )
    app.add_middleware(  # chat: tope de cuerpo derivado de los límites del mensaje y límite por IP
        RequestGuardMiddleware,
        path=ASSISTANT_CHAT_PATH,
        max_body_bytes=_assistant_max_body_bytes(settings),
        rate_limit=settings.rate_limit_write_ip,
        trusted_proxy_hops=settings.trusted_proxy_hops,
        too_large_error=PAYLOAD_TOO_LARGE,
    )
    app.add_middleware(  # contador propio: el cupo de packing es independiente del de análisis
        RequestGuardMiddleware,
        path=PACKING_PATH,
        max_body_bytes=settings.max_body_bytes_packing,
        rate_limit=settings.rate_limit_packing,
        trusted_proxy_hops=settings.trusted_proxy_hops,
        too_large_error=PAYLOAD_TOO_LARGE,
    )
    # /auth/*: tope del cuerpo en todos (se rechaza antes de parsear) y, por IP, registro y refresh.
    # El login se limita por fallos en el router; logout es idempotente y barato.
    for name, rate_limit in (
        ("register", settings.rate_limit_register),
        ("login", None),
        ("refresh", settings.rate_limit_refresh),
        ("logout", None),
    ):
        app.add_middleware(
            RequestGuardMiddleware,
            path=f"{AUTH_PREFIX}/{name}",
            max_body_bytes=settings.max_body_bytes_auth,
            rate_limit=rate_limit,
            trusted_proxy_hops=settings.trusted_proxy_hops,
            too_large_error=PAYLOAD_TOO_LARGE,
        )
    # Registro cerrado (spec 03c): la guarda más externa de /auth/register, antes del tope de
    # cuerpo, del límite por IP y de cualquier validación.
    app.add_middleware(
        RegistrationModeGuard,
        path=f"{AUTH_PREFIX}/register",
        is_open=registration_allowed(settings.registration_mode),
    )
    app.add_middleware(  # escrituras del inventario: tope de cuerpo y límite por IP (RN-12, RN-13)
        RequestGuardMiddleware,
        path="/api/v1/(inventario)",
        path_pattern=INVENTORY_WRITE_PATHS,
        methods=("POST", "PUT", "PATCH", "DELETE"),  # PUT: planificador (spec 09)
        max_body_bytes=settings.max_body_bytes_inventory,
        rate_limit=settings.rate_limit_write_ip,
        trusted_proxy_hops=settings.trusted_proxy_hops,
        too_large_error=PAYLOAD_TOO_LARGE,
    )
    app.add_middleware(  # DELETE /users/me lleva la contraseña en el cuerpo
        RequestGuardMiddleware,
        path="/api/v1/users/me",
        method="DELETE",
        max_body_bytes=settings.max_body_bytes_auth,
        rate_limit=None,
        trusted_proxy_hops=settings.trusted_proxy_hops,
        too_large_error=PAYLOAD_TOO_LARGE,
    )
    app.middleware("http")(security_headers_middleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_origin_regex=None if pro else DEV_ORIGIN_REGEX,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        allow_credentials=True,  # cookie de refresh (los orígenes son una lista explícita)
    )
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(config.router)
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(rooms.router)
    app.include_router(catalog.router)
    app.include_router(moves.router)
    app.include_router(planner.router)
    app.include_router(budget.router)
    app.include_router(profile.router)
    app.include_router(budget.geo_router)
    app.include_router(inventory_rooms.router)
    app.include_router(items.router)
    app.include_router(packing.router)
    app.include_router(assistant.router)
    return app


app = create_app()
