"""Composition root: la ÚNICA selección de adaptadores por entorno (spec deployment, RN-3).

`domain` y `application` no conocen el entorno. En `dev` se usan fakes (sin red ni claves); en
`pro`, los adaptadores reales. `main.py` solo invoca `build_adapters` y reparte el resultado.
"""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from sqlalchemy.ext.asyncio import async_sessionmaker

from moveeasy.application.ports import (
    CatalogRepository,
    Clock,
    IdGenerator,
    ImageSanitizer,
    ItemRepository,
    MoveRepository,
    PackingRulesRepository,
    PasswordHasher,
    ReadinessProbe,
    RefreshTokenRepository,
    RoomRepository,
    TokenService,
    UsageQuotaRepository,
    UserRepository,
    VisionAnalyzer,
)
from moveeasy.application.session_service import SessionIssuer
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
from moveeasy.infrastructure.persistence.engine import create_engine
from moveeasy.infrastructure.persistence.repositories import (
    SqlItemRepository,
    SqlMoveRepository,
    SqlRefreshTokenRepository,
    SqlRoomRepository,
    SqlUsageQuotaRepository,
    SqlUserRepository,
)
from moveeasy.infrastructure.persistence.unavailable import (
    UnavailableItemRepository,
    UnavailableMoveRepository,
    UnavailableRefreshTokenRepository,
    UnavailableRoomRepository,
    UnavailableUsageQuotaRepository,
    UnavailableUserRepository,
)
from moveeasy.infrastructure.readiness import (
    CachedReadinessProbe,
    FakeReadinessProbe,
    PostgresReadinessProbe,
)
from moveeasy.infrastructure.security.argon2_hasher import Argon2PasswordHasher
from moveeasy.infrastructure.security.jwt_service import JwtTokenService
from moveeasy.infrastructure.system import SystemClock, UuidGenerator


@dataclass(frozen=True)
class Adapters:
    catalog_repository: CatalogRepository
    packing_rules_repository: PackingRulesRepository
    image_sanitizer: ImageSanitizer
    vision_analyzer: VisionAnalyzer
    readiness_probe: ReadinessProbe
    # --- Autenticación (spec 03) ---
    clock: Clock
    id_generator: IdGenerator
    password_hasher: PasswordHasher
    token_service: TokenService
    user_repository: UserRepository
    refresh_token_repository: RefreshTokenRepository
    usage_quota_repository: UsageQuotaRepository
    session_issuer: SessionIssuer
    # --- Inventario (spec 06) ---
    move_repository: MoveRepository
    room_repository: RoomRepository
    item_repository: ItemRepository
    dispose: Callable[[], Awaitable[None]]  # libera el motor de BD al apagar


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


def _vision_analyzer(settings: Settings, catalog: CatalogRepository) -> VisionAnalyzer:
    if settings.app_env != "pro":
        return FakeVisionAnalyzer()
    key = settings.gemini_api_key
    if key is None:  # Settings ya lo exige en pro; defensa por si se construye a mano
        raise ConfigurationError("Configuración inválida: GEMINI_API_KEY: falta (obligatoria)")
    return GeminiVisionAnalyzer(
        create_gemini_client(key.get_secret_value()),
        settings.gemini_vision_model,
        thinking_level=settings.gemini_thinking_level,
        catalog=catalog.get_catalog(),
    )


def _readiness_probe(settings: Settings) -> ReadinessProbe:
    # En pro DATABASE_URL es obligatoria. En dev sin BD configurada (p. ej. los tests) se usa
    # una sonda fake que siempre responde lista.
    if settings.database_url is None:
        return FakeReadinessProbe()
    # Con caché: /health/ready es público y no puede abrir una conexión por llamada (RN-14)
    return CachedReadinessProbe(PostgresReadinessProbe(settings.database_url.get_secret_value()))


def _jwt_secret(settings: Settings) -> str:
    secret = settings.jwt_secret
    if secret is None:  # Settings ya lo exige en pro y lo genera en dev; defensa
        raise ConfigurationError("Configuración inválida: JWT_SECRET: falta (obligatoria)")
    if settings.jwt_secret_is_ephemeral:
        logging.getLogger("moveeasy.startup").warning(
            "jwt_secret_ephemeral: JWT_SECRET no definida; se usa una efímera (un solo proceso, "
            "los tokens no sobreviven a un reinicio)"
        )
    return secret.get_secret_value()


def build_adapters(
    settings: Settings,
    *,
    catalog_path: Path | None = None,
    packing_rules_path: Path | None = None,
) -> Adapters:
    catalog_repository, rules_repository = _load_data(
        catalog_path or DEFAULT_CATALOG_PATH, packing_rules_path or DEFAULT_PACKING_RULES_PATH
    )
    clock, ids = SystemClock(), UuidGenerator()
    token_service = JwtTokenService(
        secret=_jwt_secret(settings),
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
        access_ttl_minutes=settings.access_token_ttl_minutes,
    )
    users: UserRepository
    tokens: RefreshTokenRepository
    quota: UsageQuotaRepository
    moves: MoveRepository
    rooms: RoomRepository
    inventory_items: ItemRepository
    dispose: Callable[[], Awaitable[None]]
    if settings.database_url is None:  # dev sin BD (tests de la API): auth responde 503
        users = UnavailableUserRepository()
        tokens = UnavailableRefreshTokenRepository()
        quota = UnavailableUsageQuotaRepository()
        moves = UnavailableMoveRepository()
        rooms = UnavailableRoomRepository()
        inventory_items = UnavailableItemRepository()

        async def dispose() -> None:
            return None
    else:
        # Pool acotado (spec 07a §8.1): con el session pooler cada conexión ocupa una del pooler
        engine = create_engine(
            settings.database_url.get_secret_value(),
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
        )
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        users = SqlUserRepository(sessions)
        tokens = SqlRefreshTokenRepository(sessions)
        quota = SqlUsageQuotaRepository(sessions)
        moves = SqlMoveRepository(sessions)
        rooms = SqlRoomRepository(sessions)
        inventory_items = SqlItemRepository(sessions)
        dispose = engine.dispose
    return Adapters(
        catalog_repository=catalog_repository,
        packing_rules_repository=rules_repository,
        image_sanitizer=PillowImageSanitizer(),
        vision_analyzer=_vision_analyzer(settings, catalog_repository),
        readiness_probe=_readiness_probe(settings),
        clock=clock,
        id_generator=ids,
        password_hasher=Argon2PasswordHasher(
            time_cost=settings.argon2_time_cost,
            memory_cost_kib=settings.argon2_memory_cost_kib,
            parallelism=settings.argon2_parallelism,
        ),
        token_service=token_service,
        user_repository=users,
        refresh_token_repository=tokens,
        usage_quota_repository=quota,
        session_issuer=SessionIssuer(
            tokens, token_service, clock, ids, timedelta(days=settings.refresh_token_ttl_days)
        ),
        move_repository=moves,
        room_repository=rooms,
        item_repository=inventory_items,
        dispose=dispose,
    )
