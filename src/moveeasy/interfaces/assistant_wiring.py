"""Cableado de los adaptadores del asistente que comparten la API y los comandos (spec 07a D-A9).

Es parte de la composición: aquí, y solo aquí, se elige entre el adaptador *fake* (dev: sin red ni
claves) y el real (pro). `application` no conoce el entorno.
"""

from dataclasses import dataclass
from uuid import UUID

from pydantic import SecretStr

from moveeasy.application.assistant.ask_assistant import AskAssistant, AssistantLimits
from moveeasy.application.assistant.errors import AssistantNotEnabledError
from moveeasy.application.assistant.llm import LLMClient
from moveeasy.application.assistant.ports import EmbeddingClient, FieldHelpCatalog
from moveeasy.application.assistant.quota import QuotaMeteredLLMClient
from moveeasy.application.assistant.rag import ContextRetriever
from moveeasy.application.assistant.read_tools.boxes import (
    GetBoxContents,
    ListBoxes,
    ListFragileItems,
)
from moveeasy.application.assistant.read_tools.checklist.details import GetTaskDetails
from moveeasy.application.assistant.read_tools.checklist.listing import (
    GetUpcomingTasks,
    ListChecklistTasks,
)
from moveeasy.application.assistant.read_tools.checklist.overview import GetMoveOverview
from moveeasy.application.assistant.read_tools.checklist.search import SearchChecklistTasks
from moveeasy.application.assistant.read_tools.estimate import ExplainBoxEstimate
from moveeasy.application.assistant.read_tools.rooms import GetRoomObjects, ListRooms
from moveeasy.application.assistant.read_tools.support import ToolLimits
from moveeasy.application.assistant.tools import ToolRegistry
from moveeasy.application.build_packing_plan import BuildPackingPlan
from moveeasy.application.planner.calendar import LocalCalendar
from moveeasy.application.planner.ports import ChecklistReader, PlannerReader
from moveeasy.application.ports import (
    CatalogRepository,
    Clock,
    ItemRepository,
    MoveRepository,
    PackingRulesRepository,
    RoomRepository,
    TaskCatalogRepository,
    UsageQuotaRepository,
    UserRepository,
)
from moveeasy.infrastructure.assistant_agent import LangGraphAssistantAgent
from moveeasy.infrastructure.config import ConfigurationError, Settings
from moveeasy.infrastructure.fake_embeddings import HashingEmbeddingClient
from moveeasy.infrastructure.fake_llm import FakeLLMClient
from moveeasy.infrastructure.gemini_embeddings import GeminiEmbeddingClient
from moveeasy.infrastructure.gemini_llm import GeminiLLMClient
from moveeasy.infrastructure.gemini_vision import create_gemini_client


def build_embedding_client(
    app_env: str, api_key: SecretStr | None, model: str, dimension: int
) -> EmbeddingClient:
    if app_env != "pro":
        return HashingEmbeddingClient(dimension)
    if api_key is None:  # Settings ya lo exige en pro; defensa por si se construye a mano
        raise ConfigurationError("Configuración inválida: GEMINI_API_KEY: falta (obligatoria)")
    return GeminiEmbeddingClient(create_gemini_client(api_key.get_secret_value()), model, dimension)


def build_llm_client(settings: Settings) -> LLMClient:
    if settings.app_env != "pro":
        return FakeLLMClient()
    key = settings.gemini_api_key
    if key is None:  # Settings ya lo exige en pro; defensa por si se construye a mano
        raise ConfigurationError("Configuración inválida: GEMINI_API_KEY: falta (obligatoria)")
    return GeminiLLMClient(
        create_gemini_client(
            key.get_secret_value(), timeout_s=settings.assistant_request_timeout_s
        ),
        settings.assistant_llm_model,
        timeout_s=settings.assistant_request_timeout_s,
    )


@dataclass(frozen=True)
class ChecklistToolDeps:
    """Lo que necesitan las herramientas del checklist (spec 07c): SOLO puertos de lectura."""

    planners: PlannerReader
    items: ChecklistReader
    task_catalog: TaskCatalogRepository
    calendar: LocalCalendar


def build_tool_registry(
    limits: ToolLimits,
    max_plan_boxes: int,
    *,
    moves: MoveRepository,
    rooms: RoomRepository,
    items: ItemRepository,
    catalog: CatalogRepository,
    rules: PackingRulesRepository,
    checklist: ChecklistToolDeps | None = None,
) -> ToolRegistry:
    """Registro cerrado de las herramientas de LECTURA: seis de la 07b y, si se aporta `checklist`,
    las cinco de la 07c (spec 07c, AC-11: el agente no cambia, solo se registran). Los
    repositorios completos solo se usan aquí, en la composición: las herramientas reciben los
    puertos de lectura y el caso de uso `BuildPackingPlan` ya construido (D-B15)."""
    plan = BuildPackingPlan(moves, rooms, items, catalog, rules, max_boxes=max_plan_boxes)
    registry = ToolRegistry()
    for tool in (
        ListRooms(moves, rooms, limits),
        GetRoomObjects(moves, rooms, items, limits),
        ListBoxes(moves, rooms, plan, limits),
        GetBoxContents(moves, rooms, plan, limits),
        ExplainBoxEstimate(moves, rooms, plan, rules, limits),
        ListFragileItems(moves, rooms, items, plan, limits),
    ):
        registry.register(tool)
    if checklist is not None:
        for checklist_tool in (
            GetMoveOverview(moves, checklist.planners, checklist.items, checklist.calendar),
            ListChecklistTasks(
                moves, checklist.planners, checklist.items, checklist.calendar, limits
            ),
            GetUpcomingTasks(
                moves, checklist.planners, checklist.items, checklist.calendar, limits
            ),
            GetTaskDetails(
                moves,
                checklist.planners,
                checklist.items,
                checklist.task_catalog,
                checklist.calendar,
            ),
            SearchChecklistTasks(
                moves, checklist.planners, checklist.items, checklist.calendar, limits
            ),
        ):
            registry.register(checklist_tool)
    return registry


class AssistantFactory:
    """Construye el `AskAssistant` de UNA petición: el LLM lleva la cuota del usuario autenticado
    (decorador de la 03b), de modo que cada mensaje reserva una unidad al invocar al modelo."""

    def __init__(
        self,
        settings: Settings,
        *,
        llm: LLMClient,
        retriever: ContextRetriever,
        tools: ToolRegistry,
        catalog: FieldHelpCatalog,
        moves: MoveRepository,
        quota: UsageQuotaRepository,
        users: UserRepository,
        clock: Clock,
        system_prompt: str,
    ) -> None:
        self._settings = settings
        self._llm, self._retriever, self._tools, self._catalog = llm, retriever, tools, catalog
        self._moves, self._quota, self._users, self._clock = moves, quota, users, clock
        self._system_prompt = system_prompt

    def for_user(self, user_id: UUID) -> AskAssistant:
        settings = self._settings
        if not settings.assistant_enabled:  # interruptor general: sin tocar contadores ni LLM
            raise AssistantNotEnabledError
        metered = QuotaMeteredLLMClient(
            self._llm,
            self._quota,
            self._users,
            self._clock,
            user_id=user_id,
            default_limit=settings.assistant_daily_message_quota,
            global_cap=settings.assistant_global_cap,
        )
        agent = LangGraphAssistantAgent(
            metered,
            self._retriever,
            self._tools,
            system_prompt=self._system_prompt,
            max_output_tokens=settings.assistant_max_output_tokens,
            request_timeout_s=settings.assistant_request_timeout_s,
            max_steps=settings.assistant_agent_max_steps,
            max_tool_calls=settings.assistant_agent_max_tool_calls,
            tool_timeout_s=settings.assistant_tool_timeout_s,
        )
        limits = AssistantLimits(
            settings.assistant_max_message_chars, settings.assistant_max_history_messages
        )
        return AskAssistant(agent, self._catalog, self._tools, self._moves, limits)
