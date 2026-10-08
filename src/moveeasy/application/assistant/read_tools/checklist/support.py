"""Soporte común de las herramientas del checklist (spec 07c §5, D3, D4, D10)."""

from dataclasses import dataclass
from datetime import date
from typing import Any

from moveeasy.application.assistant.read_tools.support import (
    MoveScope,
    ToolLimits,
    clean_text,
    resolve_move,
    success_with_list,
)
from moveeasy.application.assistant.tools import ToolContext, ToolFailure, ToolSuccess
from moveeasy.application.planner.calendar import LocalCalendar
from moveeasy.application.planner.ports import PlannerReader
from moveeasy.application.ports import MoveReader
from moveeasy.domain.inventory import Move
from moveeasy.domain.planner import ChecklistItem, MovePlanner, Phase
from moveeasy.domain.planner_rules import compute_urgency

TITLE_MAX_CHARS = 120  # título de una tarea: el máximo que admite la 09
NOTE_MAX_CHARS = 280

PHASE_LABELS: dict[Phase, str] = {
    Phase.TWO_MONTHS: "2 meses antes",
    Phase.ONE_MONTH: "1 mes antes",
    Phase.ONE_WEEK: "1 semana antes",
    Phase.D_DAY: "Día de la mudanza",
    Phase.AFTER: "Después de la mudanza",
}
# Clave de enlace de la app que el asistente puede sugerir (no es una URL)
PLANNER_LINK = "planner"


@dataclass(frozen=True)
class PlannerScope:
    """La mudanza resuelta, su planificador y «hoy» (una sola lectura de reloj por llamada)."""

    move: Move
    planner: MovePlanner
    other_moves_exist: bool
    today: date


def no_planner(other_moves_exist: bool) -> ToolSuccess:
    """Sin mudanza resuelta o sin planificador en ella (spec 07c D10): no es un error."""
    return ToolSuccess(
        {"has_planner": False, "other_moves_exist": other_moves_exist, "app_link": PLANNER_LINK}
    )


async def resolve_planner(
    moves: MoveReader, planners: PlannerReader, calendar: LocalCalendar, context: ToolContext
) -> PlannerScope | ToolSuccess | ToolFailure:
    """Mudanza que consulta la herramienta (D10, sin argumento: la elige el servidor) y su
    planificador. Devuelve `ToolSuccess(has_planner=false)` si no hay mudanza o planificador."""
    scope = await resolve_move(moves, context, None)
    if isinstance(scope, ToolFailure):  # no ocurre sin `move_id`; se propaga por si cambia
        return scope
    if scope is None:
        return no_planner(False)
    planner = await planners.get(context.user_id, scope.move.id)  # filtrado por usuario y mudanza
    if planner is None:
        return no_planner(scope.other_moves_exist)
    return PlannerScope(scope.move, planner, scope.other_moves_exist, calendar.today())


def task_summary(item: ChecklistItem, today: date) -> dict[str, Any]:
    """Forma común de tarea (spec 07c §5). Todo lo calculado lo calcula el servidor (D3)."""
    urgency = compute_urgency(item, today)
    return {
        "id": str(item.id),
        "title": clean_text(item.title, TITLE_MAX_CHARS),
        "phase": item.phase.value,
        "phase_label": PHASE_LABELS[item.phase],
        "due_date": item.due_date.isoformat(),
        "days_from_today": (item.due_date - today).days,
        "status": item.status.value,
        "urgency": urgency.value if urgency else None,
        "priority": item.priority.value,
        "is_custom": item.is_custom,
        "compressed": item.compressed,
    }


def limits_for(requested: int, limits: ToolLimits) -> ToolLimits:
    """`limit` pedido, acotado también por los topes de la 07b (D11): el efectivo lo marca el de
    caracteres al recortar, siempre por el prefijo del orden estándar."""
    return ToolLimits(min(requested, limits.max_items), limits.max_result_chars)


def tasks_result(
    build_extra: dict[str, Any], rows: list[dict[str, Any]], requested: int, limits: ToolLimits
) -> ToolSuccess:
    """`items` recortados por `limit` y por caracteres; `total_matching` es el recuento real y el
    número devuelto nunca lo supera (D11)."""

    def build(shown: list[Any]) -> dict[str, Any]:
        return {**build_extra, "total_matching": len(rows), "returned": len(shown), "items": shown}

    return success_with_list(build, rows, limits_for(requested, limits))


__all__ = [
    "MoveScope",
    "PHASE_LABELS",
    "PLANNER_LINK",
    "PlannerScope",
    "limits_for",
    "no_planner",
    "resolve_planner",
    "task_summary",
    "tasks_result",
]
