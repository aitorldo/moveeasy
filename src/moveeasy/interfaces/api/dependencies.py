"""Providers de dependencias. Las implementaciones se cablean en `main.create_app`."""

from typing import Annotated, Any
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from moveeasy.application.analyze_room import AnalyzeRoom
from moveeasy.application.assistant.feedback import SubmitAssistantFeedback
from moveeasy.application.authenticate_user import AuthenticateUser
from moveeasy.application.budget.use_cases import (
    ComputeBudget,
    DeleteBudgetInputs,
    GetBudgetInputs,
    SearchMunicipalities,
    UpsertBudgetInputs,
)
from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.application.delete_account import DeleteAccount
from moveeasy.application.errors import InvalidAccessTokenError
from moveeasy.application.estimate_packing import EstimatePacking
from moveeasy.application.generate_box_labels import GenerateBoxLabels
from moveeasy.application.get_current_user import GetCurrentUser
from moveeasy.application.inventory import (
    AddItem,
    CreateMove,
    CreateRoom,
    DeleteItem,
    DeleteMove,
    DeleteRoom,
    GetMove,
    GetRoomDetail,
    ImportAnalysisProposal,
    InventoryLimits,
    ListMoves,
    UpdateItem,
    UpdateMove,
    UpdateRoom,
)
from moveeasy.application.list_catalog import ListCatalog
from moveeasy.application.login_user import LoginUser
from moveeasy.application.logout import Logout
from moveeasy.application.planner.calendar import LocalCalendar
from moveeasy.application.planner.items import (
    CreateCustomItem,
    DeleteCustomItem,
    GetProgress,
    ListItems,
)
from moveeasy.application.planner.items import UpdateItem as UpdateChecklistItem
from moveeasy.application.planner.planner import (
    DeletePlanner,
    GetPlanner,
    PlannerLimits,
    RegenerateChecklist,
    UpsertPlanner,
)
from moveeasy.application.ports import (
    CatalogRepository,
    Clock,
    ImageSanitizer,
    PackingRulesRepository,
    ReadinessProbe,
    TokenService,
    VisionAnalyzer,
)
from moveeasy.application.profile.use_cases import GetMoveProfile, ResolveProfile, UpdateMoveProfile
from moveeasy.application.quota import GetAnalysisQuota, QuotaMeteredVisionAnalyzer
from moveeasy.application.refresh_session import RefreshSession
from moveeasy.application.register_user import RegisterUser
from moveeasy.application.register_user_public import GetPublicConfig, RegisterUserPublic
from moveeasy.domain.services import PackingCalculator, RoomAnalysisBuilder
from moveeasy.domain.volume import VolumePolicy
from moveeasy.infrastructure.config import Settings, get_settings
from moveeasy.interfaces.api.client_ip import resolve_client_ip
from moveeasy.interfaces.api.origins import is_origin_allowed
from moveeasy.interfaces.api.rate_limiting import (
    AssistantRateLimitExceededError,
    RateLimitExceededError,
)
from moveeasy.interfaces.assistant_wiring import AssistantFactory


def get_catalog_repository(request: Request) -> CatalogRepository:
    repository: CatalogRepository = request.app.state.catalog_repository
    return repository


def get_image_sanitizer(request: Request) -> ImageSanitizer:
    sanitizer: ImageSanitizer = request.app.state.image_sanitizer
    return sanitizer


def get_vision_analyzer(request: Request) -> VisionAnalyzer:
    analyzer: VisionAnalyzer = request.app.state.vision_analyzer
    return analyzer


def get_metered_vision_analyzer(
    request: Request,
    user_id: "CurrentUserId",
    analyzer: Annotated[VisionAnalyzer, Depends(get_vision_analyzer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> VisionAnalyzer:
    """El analizador con la cuota diaria del usuario autenticado (RN-17)."""
    state = request.app.state
    return QuotaMeteredVisionAnalyzer(
        analyzer,
        state.usage_quota_repository,
        state.user_repository,
        state.clock,
        user_id=user_id,
        default_limit=settings.daily_quota_limit,
        global_cap=settings.global_cap_limit,
    )


def get_analyze_room(
    sanitizer: Annotated[ImageSanitizer, Depends(get_image_sanitizer)],
    analyzer: Annotated[VisionAnalyzer, Depends(get_metered_vision_analyzer)],
    catalog_repository: Annotated[CatalogRepository, Depends(get_catalog_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AnalyzeRoom:
    builder = RoomAnalysisBuilder(_policy(settings))  # cotas de volumen configurables (RN-2)
    return AnalyzeRoom(sanitizer, analyzer, catalog_repository, builder)


def get_list_catalog(
    catalog_repository: Annotated[CatalogRepository, Depends(get_catalog_repository)],
) -> ListCatalog:
    return ListCatalog(catalog_repository)


def get_packing_rules_repository(request: Request) -> PackingRulesRepository:
    repository: PackingRulesRepository = request.app.state.packing_rules_repository
    return repository


def get_estimate_packing(
    rules_repository: Annotated[PackingRulesRepository, Depends(get_packing_rules_repository)],
    catalog_repository: Annotated[CatalogRepository, Depends(get_catalog_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> EstimatePacking:
    calculator = PackingCalculator(max_boxes=settings.max_plan_boxes)
    return EstimatePacking(rules_repository, catalog_repository, calculator)


def get_readiness_probe(request: Request) -> ReadinessProbe:
    probe: ReadinessProbe = request.app.state.readiness_probe
    return probe


# --- Autenticación (spec 03) -----------------------------------------------------------------


def get_clock(request: Request) -> Clock:
    clock: Clock = request.app.state.clock
    return clock


def get_token_service(request: Request) -> TokenService:
    service: TokenService = request.app.state.token_service
    return service


_bearer = HTTPBearer(auto_error=False)


def unauthorized() -> HTTPException:
    return HTTPException(status_code=401, headers={"WWW-Authenticate": "Bearer"})


def get_current_user_id(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    token_service: Annotated[TokenService, Depends(get_token_service)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> UUID:
    """Dependencia de autenticación: access token válido -> id del usuario (sin tocar la BD).

    Es la que protege los endpoints (RN-7); el test de rutas comprueba que cuelga de cada ruta
    no pública. Cualquier fallo es un 401 genérico con `WWW-Authenticate: Bearer`.
    """
    if credentials is None or not credentials.credentials:
        raise unauthorized()
    try:
        return token_service.verify_access_token(credentials.credentials, clock.now())
    except InvalidAccessTokenError:
        raise unauthorized() from None


CurrentUserId = Annotated[UUID, Depends(get_current_user_id)]


def require_allowed_origin(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> None:
    """RN-13: `Origin` presente y no permitido -> 403. Ausente se permite (curl, tests)."""
    origin = request.headers.get("origin")
    if origin is not None and not is_origin_allowed(origin, settings):
        raise HTTPException(status_code=403)


def get_register_user(request: Request) -> RegisterUser:
    s = request.app.state
    return RegisterUser(s.user_repository, s.password_hasher, s.clock, s.id_generator)


def get_register_user_public(request: Request) -> RegisterUserPublic:
    s = request.app.state
    register = RegisterUser(s.user_repository, s.password_hasher, s.clock, s.id_generator)
    return RegisterUserPublic(s.registration_settings, s.captcha_verifier, register)


def get_public_config(request: Request) -> GetPublicConfig:
    return GetPublicConfig(request.app.state.registration_settings)


def get_login_user(request: Request) -> LoginUser:
    s = request.app.state
    return LoginUser(AuthenticateUser(s.user_repository, s.password_hasher), s.session_issuer)


def get_refresh_session(request: Request) -> RefreshSession:
    s = request.app.state
    return RefreshSession(s.user_repository, s.refresh_token_repository, s.session_issuer, s.clock)


def get_logout(request: Request) -> Logout:
    s = request.app.state
    return Logout(s.refresh_token_repository, s.clock)


def get_get_current_user(request: Request) -> GetCurrentUser:
    return GetCurrentUser(request.app.state.user_repository)


def get_client_ip(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> str:
    peer = request.client.host if request.client else None
    return resolve_client_ip(peer, request.scope["headers"], settings.trusted_proxy_hops)


ClientIp = Annotated[str, Depends(get_client_ip)]


def enforce_analyze_user_limit(user_id: CurrentUserId, request: Request) -> None:
    """RN-9: límite por usuario (después de autenticar) en los endpoints de análisis."""
    request.app.state.analyze_user_limiter.check(str(user_id))


def enforce_assistant_user_limit(user_id: CurrentUserId, request: Request) -> None:
    """07a RN-17: límite por usuario y minuto del chat (después de autenticar)."""
    try:
        request.app.state.assistant_user_limiter.check(str(user_id))
    except RateLimitExceededError as exc:
        raise AssistantRateLimitExceededError(exc.retry_after) from None


def get_assistant_factory(request: Request) -> AssistantFactory:
    factory: AssistantFactory = request.app.state.assistant_factory
    return factory


def get_submit_assistant_feedback(request: Request) -> SubmitAssistantFeedback:
    s = request.app.state
    return SubmitAssistantFeedback(s.feedback_repository, s.field_help_catalog, s.clock)


def get_analysis_quota(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> GetAnalysisQuota:
    state = request.app.state
    return GetAnalysisQuota(
        state.usage_quota_repository,
        state.user_repository,
        state.clock,
        default_limit=settings.daily_quota_limit,
    )


def get_delete_account(request: Request) -> DeleteAccount:
    s = request.app.state
    return DeleteAccount(s.user_repository, s.refresh_token_repository, s.password_hasher, s.clock)


# --- Inventario (spec 06) -------------------------------------------------------------------


def enforce_write_user_limit(user_id: CurrentUserId, request: Request) -> None:
    """RN-13: límite de escrituras por usuario (después de autenticar), además del de IP."""
    request.app.state.write_user_limiter.check(str(user_id))


def _limits(settings: Settings) -> InventoryLimits:
    return InventoryLimits(
        max_moves=settings.max_moves_per_user,
        max_rooms_per_move=settings.max_rooms_per_move,
        max_items_per_room=settings.max_items_per_room,
    )


def _policy(settings: Settings) -> VolumePolicy:
    return VolumePolicy(
        uncataloged_min_m3=settings.uncataloged_volume_min_m3,
        uncataloged_max_m3=settings.uncataloged_volume_max_m3,
        max_object_volume_m3=settings.max_object_volume_m3,
    )


SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_create_move(request: Request, settings: SettingsDep) -> CreateMove:
    s = request.app.state
    return CreateMove(s.move_repository, s.clock, s.id_generator, _limits(settings))


def get_list_moves(request: Request) -> ListMoves:
    return ListMoves(request.app.state.move_repository)


def get_get_move(request: Request) -> GetMove:
    s = request.app.state
    return GetMove(s.move_repository, s.room_repository)


def get_update_move(request: Request) -> UpdateMove:
    s = request.app.state
    return UpdateMove(s.move_repository, s.clock)


def get_delete_move(request: Request) -> DeleteMove:
    return DeleteMove(request.app.state.move_repository)


def get_create_room(request: Request, settings: SettingsDep) -> CreateRoom:
    s = request.app.state
    return CreateRoom(s.room_repository, s.clock, s.id_generator, _limits(settings))


def get_update_room(request: Request) -> UpdateRoom:
    s = request.app.state
    return UpdateRoom(s.room_repository, s.clock)


def get_delete_room(request: Request) -> DeleteRoom:
    return DeleteRoom(request.app.state.room_repository)


def get_get_room_detail(request: Request) -> GetRoomDetail:
    s = request.app.state
    return GetRoomDetail(s.room_repository, s.item_repository, s.catalog_repository)


def get_add_item(request: Request, settings: SettingsDep) -> AddItem:
    s = request.app.state
    return AddItem(
        s.item_repository, s.catalog_repository, s.clock, s.id_generator,
        _limits(settings), _policy(settings),
    )  # fmt: skip


def get_update_item(request: Request, settings: SettingsDep) -> UpdateItem:
    s = request.app.state
    return UpdateItem(s.item_repository, s.catalog_repository, s.clock, _policy(settings))


def get_delete_item(request: Request) -> DeleteItem:
    return DeleteItem(request.app.state.item_repository)


def get_import_proposal(request: Request, settings: SettingsDep) -> ImportAnalysisProposal:
    s = request.app.state
    return ImportAnalysisProposal(
        s.item_repository, s.catalog_repository, s.clock, s.id_generator,
        _limits(settings), _policy(settings),
    )  # fmt: skip


def get_build_packing_plan(request: Request, settings: SettingsDep) -> BuildPackingPlan:
    s = request.app.state
    return BuildPackingPlan(
        s.move_repository, s.room_repository, s.item_repository,
        s.catalog_repository, s.packing_rules_repository, max_boxes=settings.max_plan_boxes,
    )  # fmt: skip


# --- Etiquetas de cajas en PDF (spec 08) ------------------------------------------------------


def enforce_box_labels_limit(user_id: CurrentUserId, request: Request) -> None:
    """Spec 08 §5.5: límite por usuario (después de autenticar); la generación cuesta CPU."""
    request.app.state.box_labels_limiter.check(str(user_id))


def get_generate_box_labels(
    request: Request,
    settings: SettingsDep,
    plan: Annotated[BuildPackingPlan, Depends(get_build_packing_plan)],
) -> GenerateBoxLabels:
    s = request.app.state
    return GenerateBoxLabels(
        s.move_repository, plan, s.label_renderer,
        max_boxes=settings.max_boxes_per_pdf,
        render_timeout_s=settings.label_render_timeout_s,
        max_pdf_bytes=settings.max_label_pdf_bytes,
    )  # fmt: skip


# --- Planificador de mudanza (spec 09) ----------------------------------------------------------


def enforce_planner_write_limit(user_id: CurrentUserId, request: Request) -> None:
    """Spec 09 §6: límite por usuario (tras autenticar) en las escrituras del planificador."""
    request.app.state.planner_write_limiter.check(str(user_id))


def enforce_planner_regenerate_limit(user_id: CurrentUserId, request: Request) -> None:
    """Crear, actualizar y regenerar leen el plan de cajas (caro): su propio límite, más bajo."""
    request.app.state.planner_regenerate_limiter.check(str(user_id))


def _calendar(request: Request, settings: Settings) -> LocalCalendar:
    return LocalCalendar(request.app.state.clock, ZoneInfo(settings.planner_timezone))


def _planner_limits(settings: Settings) -> PlannerLimits:
    return PlannerLimits(settings.max_planner_custom_items, settings.max_planner_items)


def _planner_args(request: Request, settings: Settings) -> tuple[Any, ...]:
    s = request.app.state
    return (
        s.move_repository, s.planner_repository, s.checklist_repository, s.task_catalog,
        s.plan_facts_provider, _calendar(request, settings), s.clock, s.id_generator,
        _planner_limits(settings),
    )  # fmt: skip


def get_upsert_planner(request: Request, settings: SettingsDep) -> UpsertPlanner:
    return UpsertPlanner(
        *_planner_args(request, settings),
        profiles=_profile_reader(request),
        profile_writer=_profile_writer(request, settings),
    )


def get_regenerate_checklist(request: Request, settings: SettingsDep) -> RegenerateChecklist:
    return RegenerateChecklist(*_planner_args(request, settings))


def get_get_planner(request: Request) -> GetPlanner:
    s = request.app.state
    return GetPlanner(s.move_repository, s.planner_repository)


def get_delete_planner(request: Request) -> DeletePlanner:
    s = request.app.state
    return DeletePlanner(s.move_repository, s.planner_repository)


def get_list_checklist_items(request: Request, settings: SettingsDep) -> ListItems:
    s = request.app.state
    return ListItems(s.move_repository, s.checklist_repository, _calendar(request, settings))


def get_update_checklist_item(request: Request, settings: SettingsDep) -> UpdateChecklistItem:
    s = request.app.state
    return UpdateChecklistItem(
        s.move_repository, s.planner_repository, s.checklist_repository, s.task_catalog,
        _calendar(request, settings), s.clock,
    )  # fmt: skip


def get_create_custom_item(request: Request, settings: SettingsDep) -> CreateCustomItem:
    s = request.app.state
    return CreateCustomItem(
        s.move_repository, s.planner_repository, s.checklist_repository,
        _calendar(request, settings), s.clock, s.id_generator, _planner_limits(settings),
    )  # fmt: skip


def get_delete_custom_item(request: Request) -> DeleteCustomItem:
    s = request.app.state
    return DeleteCustomItem(s.move_repository, s.checklist_repository)


def get_planner_progress(request: Request, settings: SettingsDep) -> GetProgress:
    s = request.app.state
    return GetProgress(
        s.move_repository,
        s.planner_repository,
        s.checklist_repository,
        _calendar(request, settings),
    )


# --- Presupuesto orientativo (spec 11) ---


def enforce_budget_limit(user_id: CurrentUserId, request: Request) -> None:
    """Spec 11 §12 (A04): el cálculo lee y reparte el plan de cajas: límite por usuario."""
    request.app.state.budget_limiter.check(str(user_id))


def enforce_budget_write_limit(user_id: CurrentUserId, request: Request) -> None:
    request.app.state.write_user_limiter.check(str(user_id))


def enforce_municipalities_limit(user_id: CurrentUserId, request: Request) -> None:
    request.app.state.municipalities_limiter.check(str(user_id))


def _profile_reader(request: Request) -> ResolveProfile:
    s = request.app.state
    return ResolveProfile(s.move_repository, s.budget_inputs_repository, s.planner_repository)


def _profile_writer(request: Request, settings: Settings) -> UpdateMoveProfile:
    s = request.app.state
    return UpdateMoveProfile(
        s.move_repository,
        _profile_reader(request),
        s.municipality_catalog,
        _calendar(request, settings),
        s.clock,
    )


def get_get_move_profile(request: Request) -> GetMoveProfile:
    return GetMoveProfile(_profile_reader(request))


def get_update_move_profile(request: Request, settings: SettingsDep) -> UpdateMoveProfile:
    return _profile_writer(request, settings)


def get_upsert_budget_inputs(request: Request, settings: SettingsDep) -> UpsertBudgetInputs:
    s = request.app.state
    return UpsertBudgetInputs(
        s.move_repository,
        s.budget_inputs_repository,
        s.municipality_catalog,
        s.clock,
        _profile_writer(request, settings),
    )


def get_get_budget_inputs(request: Request) -> GetBudgetInputs:
    s = request.app.state
    return GetBudgetInputs(s.move_repository, s.budget_inputs_repository, _profile_reader(request))


def get_delete_budget_inputs(request: Request) -> DeleteBudgetInputs:
    s = request.app.state
    return DeleteBudgetInputs(s.move_repository, s.budget_inputs_repository)


def get_compute_budget(request: Request, settings: SettingsDep) -> ComputeBudget:
    s = request.app.state
    return ComputeBudget(
        s.move_repository,
        s.budget_inputs_repository,
        s.plan_summary_provider,
        s.tariff_provider,
        s.municipality_catalog,
        s.clock,
        tariff_max_age_days=settings.tariff_max_age_days,
        profiles=_profile_reader(request),
    )


def get_search_municipalities(request: Request) -> SearchMunicipalities:
    return SearchMunicipalities(request.app.state.municipality_catalog)
