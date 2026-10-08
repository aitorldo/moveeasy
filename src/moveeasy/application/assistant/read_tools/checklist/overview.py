"""`get_move_overview` (spec 07c §5.1, AC-01): panorama de la mudanza resuelta."""

from collections.abc import Mapping
from typing import Any

from moveeasy.application.assistant.read_tools.checklist.args import input_schema, parse_args
from moveeasy.application.assistant.read_tools.checklist.support import (
    PHASE_LABELS,
    PlannerScope,
    resolve_planner,
    task_summary,
)
from moveeasy.application.assistant.read_tools.support import clean_text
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
from moveeasy.domain.planner import ChecklistItem, ItemStatus, Urgency
from moveeasy.domain.planner_rules import compute_progress, compute_urgency, phase_for


def move_status(days_until_move: int) -> str:
    if days_until_move > 0:
        return "upcoming"
    return "today" if days_until_move == 0 else "past"


class GetMoveOverview(AssistantTool):
    def __init__(
        self,
        moves: MoveReader,
        planners: PlannerReader,
        items: ChecklistReader,
        calendar: LocalCalendar,
    ) -> None:
        self._moves, self._planners, self._items, self._calendar = moves, planners, items, calendar

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            "get_move_overview",
            "Panorama del planificador de la mudanza del usuario: fecha de la mudanza, días que "
            "faltan (days_until_move, negativo si ya pasó), fase actual, progreso del checklist "
            "(percent_done, hechas, pendientes), tareas vencidas y próximas a vencer, desglose por "
            "fase y la siguiente tarea. Úsala para «¿cuánto llevo hecho?», «¿cuántos días me "
            "quedan?» o un resumen general. No calcules fechas ni porcentajes tú: usa los valores "
            "devueltos. Para listar tareas usa list_checklist_tasks o get_upcoming_tasks. Si "
            "has_planner es false, el usuario aún no tiene planificador: sugiérele crearlo.",
            input_schema(),
        )

    async def execute(self, context: ToolContext, args: Mapping[str, Any]) -> ToolResult:
        parsed = parse_args(args)
        if isinstance(parsed, ToolFailure):
            return parsed
        scope = await resolve_planner(self._moves, self._planners, self._calendar, context)
        if not isinstance(scope, PlannerScope):
            return scope
        items = await self._items.list_items(context.user_id, scope.move.id)
        return ToolSuccess(overview(scope, items))


def overview(scope: PlannerScope, items: list[ChecklistItem]) -> dict[str, Any]:
    today, planner = scope.today, scope.planner
    progress = compute_progress(items, today)  # mismas cifras que GET /planner/progress (AC-01)
    days_until = (planner.move_date - today).days
    urgencies = {i.id: compute_urgency(i, today) for i in items}
    by_phase = []
    for phase in progress.by_phase:
        if phase.total == 0:
            continue
        in_phase = [i for i in items if i.phase is phase.phase]
        by_phase.append(
            {
                "phase": phase.phase.value,
                "phase_label": PHASE_LABELS[phase.phase],
                "total": phase.total,
                "done": phase.done,
                "pending": phase.total - phase.done - phase.skipped,
                "overdue": sum(1 for i in in_phase if urgencies[i.id] is Urgency.OVERDUE),
            }
        )
    current = phase_for((today - planner.move_date).days)
    return {
        "has_planner": True,
        "move_name": clean_text(scope.move.name),
        "other_moves_exist": scope.other_moves_exist,
        "move_date": planner.move_date.isoformat(),
        "days_until_move": days_until,
        "move_status": move_status(days_until),
        "current_phase": current.value,
        "current_phase_label": PHASE_LABELS[current],
        "progress": {
            "total": progress.total,
            "done": progress.done,
            "skipped": progress.skipped,
            "pending": progress.total - progress.done - progress.skipped,
            "percent_done": progress.percent_done,
        },
        "overdue_count": progress.overdue,
        "due_soon_count": sum(
            1
            for i in items
            if i.status is ItemStatus.PENDING and urgencies[i.id] is Urgency.DUE_SOON
        ),
        "by_phase": by_phase,
        "next_task": task_summary(progress.next_pending[0], today)
        if progress.next_pending
        else None,
    }
