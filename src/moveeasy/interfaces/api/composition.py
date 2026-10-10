"""Composition root: la ÚNICA selección de adaptadores por entorno (spec deployment, RN-3).

`domain` y `application` no conocen el entorno. En `dev` se usan fakes (sin red ni claves); en
`pro`, los adaptadores reales. `main.py` solo invoca `build_adapters` y reparte el resultado.
"""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import async_sessionmaker

from moveeasy.application.assistant.ports import (
    FeedbackRepository,
    FieldHelpCatalog,
    KnowledgeStore,
)
from moveeasy.application.assistant.rag import ContextRetriever
from moveeasy.application.assistant.read_tools.support import ToolLimits
from moveeasy.application.budget.ports import (
    BudgetInputsRepository,
    MunicipalityCatalog,
    PlanSummaryProvider,
    TariffProvider,
)
from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.application.planner.calendar import LocalCalendar
from moveeasy.application.planner.ports import (
    ChecklistRepository,
    PlanFactsProvider,
    PlannerRepository,
)
from moveeasy.application.ports import (
    CaptchaVerifier,
    CatalogRepository,
    Clock,
    IdGenerator,
    ImageSanitizer,
    ItemRepository,
    LabelRenderer,
    MoveRepository,
    PackingRulesRepository,
    PasswordHasher,
    ReadinessProbe,
    RefreshTokenRepository,
    RegistrationSettings,
    RoomRepository,
    TaskCatalogRepository,
    TokenService,
    UsageQuotaRepository,
    UserRepository,
    VisionAnalyzer,
)
from moveeasy.application.session_service import SessionIssuer
from moveeasy.infrastructure.assistant_agent import (
    TelemetryEnabledError,
    ensure_no_remote_tracing,
)
from moveeasy.infrastructure.assistant_prompt import (
    DEFAULT_PROMPT_PATH,
    SystemPromptError,
    load_system_prompt,
)
from moveeasy.infrastructure.budget_tariff import (
    DEFAULT_TARIFF_PATH,
    JsonTariffProvider,
    UnavailableTariffProvider,
)
from moveeasy.infrastructure.catalog import (
    DEFAULT_CATALOG_PATH,
    CatalogLoadError,
    JsonCatalogRepository,
)
from moveeasy.infrastructure.config import ConfigurationError, Settings
from moveeasy.infrastructure.fake_vision import FakeVisionAnalyzer
from moveeasy.infrastructure.field_help import (
    DEFAULT_FIELD_HELP_PATH,
    FieldHelpLoadError,
    JsonFieldHelpCatalog,
)
from moveeasy.infrastructure.gemini_vision import GeminiVisionAnalyzer, create_gemini_client
from moveeasy.infrastructure.image_sanitizer import PillowImageSanitizer
from moveeasy.infrastructure.municipality_catalog import (
    DEFAULT_MUNICIPALITIES_PATH,
    JsonMunicipalityCatalog,
    UnavailableMunicipalityCatalog,
)
from moveeasy.infrastructure.packing_rules import (
    DEFAULT_PACKING_RULES_PATH,
    JsonPackingRulesRepository,
    PackingRulesLoadError,
    ensure_rules_match_catalog,
)
from moveeasy.infrastructure.pdf.reportlab_renderer import ReportLabLabelRenderer
from moveeasy.infrastructure.persistence.budget_repositories import SqlBudgetInputsRepository
from moveeasy.infrastructure.persistence.engine import create_engine
from moveeasy.infrastructure.persistence.knowledge_store import (
    PgVectorKnowledgeStore,
    SqlFeedbackRepository,
)
from moveeasy.infrastructure.persistence.planner_repositories import (
    SqlChecklistRepository,
    SqlPlannerRepository,
)
from moveeasy.infrastructure.persistence.repositories import (
    SqlItemRepository,
    SqlMoveRepository,
    SqlRefreshTokenRepository,
    SqlRoomRepository,
    SqlUsageQuotaRepository,
    SqlUserRepository,
)
from moveeasy.infrastructure.persistence.unavailable import (
    UnavailableBudgetInputsRepository,
    UnavailableChecklistRepository,
    UnavailableFeedbackRepository,
    UnavailableItemRepository,
    UnavailableKnowledgeStore,
    UnavailableMoveRepository,
    UnavailablePlannerRepository,
    UnavailableRefreshTokenRepository,
    UnavailableRoomRepository,
    UnavailableUsageQuotaRepository,
    UnavailableUserRepository,
)
from moveeasy.infrastructure.plan_summary import PackingPlanSummaryProvider
from moveeasy.infrastructure.planner_catalog import DEFAULT_TASK_CATALOG_PATH, JsonTaskCatalog
from moveeasy.infrastructure.planner_facts import PackingPlanFactsProvider
from moveeasy.infrastructure.readiness import (
    CachedReadinessProbe,
    FakeReadinessProbe,
    PostgresReadinessProbe,
)
from moveeasy.infrastructure.registration_settings import SettingsRegistrationSettings
from moveeasy.infrastructure.security.argon2_hasher import Argon2PasswordHasher
from moveeasy.infrastructure.security.jwt_service import JwtTokenService
from moveeasy.infrastructure.system import SystemClock, UuidGenerator
from moveeasy.infrastructure.turnstile import DisabledCaptchaVerifier, TurnstileCaptchaVerifier
from moveeasy.interfaces.assistant_wiring import (
    AssistantFactory,
    ChecklistToolDeps,
    build_embedding_client,
    build_llm_client,
    build_tool_registry,
)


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
    # --- Control de registro (spec 03c) ---
    registration_settings: RegistrationSettings
    captcha_verifier: CaptchaVerifier
    # --- Inventario (spec 06) ---
    move_repository: MoveRepository
    room_repository: RoomRepository
    item_repository: ItemRepository
    label_renderer: LabelRenderer  # spec 08
    # --- Planificador (spec 09) ---
    planner_repository: PlannerRepository
    checklist_repository: ChecklistRepository
    task_catalog: TaskCatalogRepository
    plan_facts_provider: PlanFactsProvider
    # --- Presupuesto orientativo (spec 11) ---
    budget_inputs_repository: BudgetInputsRepository
    tariff_provider: TariffProvider
    municipality_catalog: MunicipalityCatalog
    plan_summary_provider: PlanSummaryProvider
    # --- Asistente (spec 07a) ---
    assistant_factory: AssistantFactory
    feedback_repository: FeedbackRepository
    field_help_catalog: FieldHelpCatalog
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


def _captcha_verifier(settings: Settings) -> CaptchaVerifier:
    """Único sitio donde se elige Turnstile / Disabled (spec 03c). `Settings` ya garantizó que
    con `turnstile` hay clave secreta."""
    if settings.captcha_provider != "turnstile" or settings.captcha_secret_key is None:
        return DisabledCaptchaVerifier()
    return TurnstileCaptchaVerifier(
        settings.captcha_secret_key.get_secret_value(),
        settings.captcha_allowed_hostnames,
        settings.captcha_timeout_seconds,
    )


def _budget_data(settings: Settings, clock: Clock) -> tuple[TariffProvider, MunicipalityCatalog]:
    """Spec 11 §8 y §9: tarifario y catálogo de municipios se validan al arrancar (fail-fast). Con
    datos de PRUEBA (`synthetic`) en pro, el presupuesto queda no disponible (D14) en lugar de
    mostrar importes ficticios; la app arranca igualmente. `BUDGET_ALLOW_SYNTHETIC=true` lo permite
    de forma explícita para probar en pro antes de tener los datos reales."""
    log = logging.getLogger("moveeasy.startup")
    provider = JsonTariffProvider(
        settings.budget_tariff_path or DEFAULT_TARIFF_PATH, today=clock.now().date()
    )
    municipalities = JsonMunicipalityCatalog(
        settings.municipalities_path or DEFAULT_MUNICIPALITIES_PATH
    )
    tariff: TariffProvider = provider
    catalog: MunicipalityCatalog = municipalities
    pro = settings.app_env == "pro" and not settings.budget_allow_synthetic
    if pro and provider.synthetic:
        log.warning("presupuesto: tarifario de prueba en pro; presupuesto no disponible")
        tariff = UnavailableTariffProvider()
    if pro and municipalities.synthetic:
        log.warning("presupuesto: catálogo de municipios de prueba en pro; no disponible")
        catalog = UnavailableMunicipalityCatalog()
    log.info(
        "presupuesto: tarifario=%s catalogo=%s",
        "disponible" if provider.available and tariff is provider else "no disponible",
        "disponible" if catalog is municipalities else "no disponible",
    )
    if provider.synthetic or municipalities.synthetic:
        log.warning("presupuesto: usando datos de PRUEBA (sin valor real)")
    return tariff, catalog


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


def _field_help_catalog() -> JsonFieldHelpCatalog:
    """Si el catálogo de ayudas es inválido la app no arranca (como el catálogo de objetos)."""
    try:
        return JsonFieldHelpCatalog(DEFAULT_FIELD_HELP_PATH)
    except FieldHelpLoadError as exc:
        logging.getLogger("moveeasy.startup").critical("startup_aborted: %s", exc)
        raise


def _no_remote_tracing() -> None:
    try:
        ensure_no_remote_tracing()
    except TelemetryEnabledError as exc:
        logging.getLogger("moveeasy.startup").critical("startup_aborted: %s", exc)
        raise ConfigurationError(f"Configuración inválida: {exc}") from None


def _system_prompt() -> str:
    try:
        return load_system_prompt(DEFAULT_PROMPT_PATH)
    except SystemPromptError as exc:
        logging.getLogger("moveeasy.startup").critical("startup_aborted: %s", exc)
        raise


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
    task_catalog_path: Path | None = None,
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
    planners: PlannerRepository
    checklists: ChecklistRepository
    knowledge: KnowledgeStore
    feedback: FeedbackRepository
    dispose: Callable[[], Awaitable[None]]
    if settings.database_url is None:  # dev sin BD (tests de la API): auth responde 503
        users = UnavailableUserRepository()
        tokens = UnavailableRefreshTokenRepository()
        quota = UnavailableUsageQuotaRepository()
        moves = UnavailableMoveRepository()
        rooms = UnavailableRoomRepository()
        inventory_items = UnavailableItemRepository()
        planners = UnavailablePlannerRepository()
        budget_inputs: BudgetInputsRepository = UnavailableBudgetInputsRepository()
        checklists = UnavailableChecklistRepository()
        knowledge = UnavailableKnowledgeStore()
        feedback = UnavailableFeedbackRepository()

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
        planners = SqlPlannerRepository(sessions)
        budget_inputs = SqlBudgetInputsRepository(sessions)
        checklists = SqlChecklistRepository(sessions)
        knowledge = PgVectorKnowledgeStore(sessions)
        feedback = SqlFeedbackRepository(sessions)
        dispose = engine.dispose
    tariff, municipalities = _budget_data(settings, clock)
    # spec 09 CA-12: un catálogo de tareas inválido impide arrancar
    task_catalog = JsonTaskCatalog(task_catalog_path or DEFAULT_TASK_CATALOG_PATH)
    _no_remote_tracing()
    field_help = _field_help_catalog()
    assistant_factory = AssistantFactory(
        settings,
        llm=build_llm_client(settings),
        retriever=ContextRetriever(
            build_embedding_client(
                settings.app_env,
                settings.gemini_api_key,
                settings.assistant_embedding_model,
                settings.assistant_embedding_dim,
            ),
            knowledge,
            top_k=settings.assistant_retrieval_top_k,
            min_similarity=settings.assistant_min_similarity,
            search_timeout_s=settings.assistant_search_timeout_s,
        ),
        tools=build_tool_registry(  # spec 07b (6) y 07c (5): herramientas de lectura
            ToolLimits(settings.assistant_tool_max_items, settings.assistant_tool_max_result_chars),
            settings.max_plan_boxes,
            moves=moves,
            rooms=rooms,
            items=inventory_items,
            catalog=catalog_repository,
            rules=rules_repository,
            checklist=ChecklistToolDeps(
                planners=planners,
                items=checklists,
                task_catalog=task_catalog,
                calendar=LocalCalendar(clock, ZoneInfo(settings.planner_timezone)),
            ),
        ),
        catalog=field_help,
        moves=moves,
        quota=quota,
        users=users,
        clock=clock,
        system_prompt=_system_prompt(),
    )
    return Adapters(
        catalog_repository=catalog_repository,
        packing_rules_repository=rules_repository,
        image_sanitizer=PillowImageSanitizer(),
        vision_analyzer=_vision_analyzer(settings, catalog_repository),
        readiness_probe=_readiness_probe(settings),
        clock=clock,
        id_generator=ids,
        registration_settings=SettingsRegistrationSettings(settings),
        captcha_verifier=_captcha_verifier(settings),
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
        label_renderer=ReportLabLabelRenderer(),
        planner_repository=planners,
        checklist_repository=checklists,
        task_catalog=task_catalog,
        plan_facts_provider=PackingPlanFactsProvider(
            BuildPackingPlan(
                moves,
                rooms,
                inventory_items,
                catalog_repository,
                rules_repository,
                max_boxes=settings.max_plan_boxes,
            )
        ),
        budget_inputs_repository=budget_inputs,
        tariff_provider=tariff,
        municipality_catalog=municipalities,
        plan_summary_provider=PackingPlanSummaryProvider(
            BuildPackingPlan(
                moves,
                rooms,
                inventory_items,
                catalog_repository,
                rules_repository,
                max_boxes=settings.max_plan_boxes,
            )
        ),
        assistant_factory=assistant_factory,
        feedback_repository=feedback,
        field_help_catalog=field_help,
        dispose=dispose,
    )
