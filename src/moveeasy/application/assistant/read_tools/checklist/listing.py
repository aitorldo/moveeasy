"""`list_checklist_tasks` y `get_upcoming_tasks` (spec 07c §5.2, §5.3; AC-02, AC-03, D10, D11)."""

from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from moveeasy.application.assistant.read_tools.checklist.args import (
    BoolArg,
    EnumArg,
    IntArg,
    input_schema,
    parse_args,
)
from moveeasy.application.assistant.read_tools.checklist.support import (
    PlannerScope,
    resolve_planner,
    task_summary,
    tasks_result,
)
from moveeasy.application.assistant.read_tools.support import ToolLimits, success_with_list
from moveeasy.application.assistant.tools import (
    AssistantTool,
    ToolContext,
    ToolFailure,
    ToolResult,
    ToolSpec,
    ToolSuccess,
)
from moveeasy.application.planner.calendar import LocalCalendar
from moveeasy.application.planner.ports import ChecklistReader, PlannerReader
from moveeasy.application.ports import MoveReader
from moveeasy.domain.planner import Category, ItemStatus, Phase, Urgency
from moveeasy.domain.planner_rules import compute_urgency, sort_items

MAX_TOOL_RESULT_ITEMS = 30  # máximo teórico (D11); el efectivo lo marca el tope de caracteres

LIMIT_NOTE = (
    " Si el resultado viene con truncated=true, no asumas que ves todas las tareas: acota con "
    "filtros (fase, estado, urgencia, categoría) o dile al usuario cuántas hay en total."
)


class _ChecklistTool(AssistantTool):
    def __init__(
        self,
        moves: MoveReader,
        planners: PlannerReader,
        items: ChecklistReader,
        calendar: LocalCalendar,
        limits: ToolLimits,
    ) -> None:
        self._moves, self._planners, self._items = moves, planners, items
        self._calendar, self._limits = calendar, limits


class ListChecklistTasks(_ChecklistTool):
    PHASE = EnumArg("phase", "Fase del checklist.", tuple(p.value for p in Phase))
    STATUS = EnumArg("status", "Estado de la tarea.", tuple(s.value for s in ItemStatus))
    URGENCY = EnumArg(
        "urgency",
        "Urgencia (solo tareas pendientes): vencida, vence en ≤ 7 días o más adelante.",
        tuple(u.value for u in Urgency),
    )
    CATEGORY = EnumArg("category", "Categoría de la tarea.", tuple(c.value for c in Category))
    ONLY_CUSTOM = BoolArg("only_custom", "Solo las tareas que añadió el propio usuario.", False)
    LIMIT = IntArg("limit", "Máximo de tareas a devolver.", 1, MAX_TOOL_RESULT_ITEMS, 15)
    ARGS = (PHASE, STATUS, URGENCY, CATEGORY, ONLY_CUSTOM, LIMIT)

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            "list_checklist_tasks",
            "Lista las tareas del checklist de la mudanza del usuario con filtros (fase, estado, "
            "urgencia, categoría, solo las propias), de la más urgente a la menos. Úsala para "
            "«enséñame lo del último mes», «¿qué tengo hecho?» o «¿qué está vencido?» "
            "(urgency=overdue). Para «qué me toca esta semana» usa mejor get_upcoming_tasks; para "
            "el progreso o los días que quedan, get_move_overview. No calcules fechas: usa "
            "days_from_today. Para saber cómo hacer una tarea no uses esta herramienta: consulta "
            "la base de conocimiento." + LIMIT_NOTE,
            input_schema(*self.ARGS),
        )

    async def execute(self, context: ToolContext, args: Mapping[str, Any]) -> ToolResult:
        parsed = parse_args(args, *self.ARGS)
        if isinstance(parsed, ToolFailure):
            return parsed
        scope = await resolve_planner(self._moves, self._planners, self._calendar, context)
        if not isinstance(scope, PlannerScope):
            return _empty(scope)
        items = await self._items.list_items(context.user_id, scope.move.id)
        today = scope.today
        matching = [i for i in sort_items(items) if _matches(i, parsed, compute_urgency(i, today))]
        rows = [task_summary(i, today) for i in matching]
        return tasks_result({"has_planner": True}, rows, parsed["limit"], self._limits)


def _matches(item: Any, parsed: Mapping[str, Any], urgency: Urgency | None) -> bool:
    return (
        ("phase" not in parsed or item.phase.value == parsed["phase"])
        and ("status" not in parsed or item.status.value == parsed["status"])
        and (
            "urgency" not in parsed or (urgency is not None and urgency.value == parsed["urgency"])
        )
        and (
            "category" not in parsed
            or (item.category and item.category.value == parsed["category"])
        )
        and (not parsed["only_custom"] or item.is_custom)
    )


def _empty(no_planner: ToolResult) -> ToolResult:
    """Sin planificador (D10): la misma respuesta de `has_planner:false` con la lista vacía."""
    if isinstance(no_planner, ToolSuccess):
        return ToolSuccess(
            {**no_planner.data, "total_matching": 0, "returned": 0, "items": []}, total=0
        )
    return no_planner


class GetUpcomingTasks(_ChecklistTool):
    WITHIN = IntArg("within_days", "Cuántos días hacia delante mirar desde hoy.", 1, 60, 7)
    OVERDUE = BoolArg("include_overdue", "Incluir también las tareas ya vencidas.", True)
    LIMIT = IntArg("limit", "Máximo de tareas a devolver.", 1, MAX_TOOL_RESULT_ITEMS, 10)
    ARGS = (WITHIN, OVERDUE, LIMIT)

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            "get_upcoming_tasks",
            "Devuelve las tareas PENDIENTES que el usuario tiene que hacer pronto: las vencidas "
            "(overdue) y las que vencen en los próximos within_days días (por defecto 7). Úsala "
            "para «¿qué me toca esta semana?» o «¿qué tengo pendiente?». Para filtrar por fase o "
            "categoría usa list_checklist_tasks. No calcules fechas: usa days_from_today. Si "
            "has_planner es false, el usuario aún no tiene planificador: sugiérele crearlo."
            + LIMIT_NOTE,
            input_schema(*self.ARGS),
        )

    async def execute(self, context: ToolContext, args: Mapping[str, Any]) -> ToolResult:
        parsed = parse_args(args, *self.ARGS)
        if isinstance(parsed, ToolFailure):
            return parsed
        scope = await resolve_planner(self._moves, self._planners, self._calendar, context)
        if not isinstance(scope, PlannerScope):
            return _empty_upcoming(scope)
        items = await self._items.list_items(context.user_id, scope.move.id)
        today = scope.today
        horizon = today + timedelta(days=parsed["within_days"])
        pending = [i for i in sort_items(items) if i.status is ItemStatus.PENDING]
        overdue = [i for i in pending if i.due_date < today] if parsed["include_overdue"] else []
        upcoming = [i for i in pending if today <= i.due_date <= horizon]
        rows = [
            {**task_summary(i, today), "_group": group}
            for group, tasks in (("overdue", overdue), ("upcoming", upcoming))
            for i in tasks
        ]
        counts = {"overdue": len(overdue), "upcoming": len(upcoming)}

        def build(shown: list[dict[str, Any]]) -> dict[str, Any]:
            def of(group: str) -> list[dict[str, Any]]:
                return [
                    {k: v for k, v in r.items() if k != "_group"}
                    for r in shown
                    if r["_group"] == group
                ]

            return {
                "has_planner": True,
                "counts": counts,
                "total_matching": len(rows),
                "returned": len(shown),
                "overdue": of("overdue"),
                "upcoming": of("upcoming"),
            }

        # Las vencidas van primero: si hay que recortar, se conservan las más urgentes (D11)
        limits = ToolLimits(
            min(parsed["limit"], self._limits.max_items), self._limits.max_result_chars
        )
        return success_with_list(build, rows, limits)


def _empty_upcoming(no_planner: ToolResult) -> ToolResult:
    if isinstance(no_planner, ToolSuccess):
        return ToolSuccess(
            {
                **no_planner.data,
                "counts": {"overdue": 0, "upcoming": 0},
                "total_matching": 0,
                "returned": 0,
                "overdue": [],
                "upcoming": [],
            },
            total=0,
        )
    return no_planner
