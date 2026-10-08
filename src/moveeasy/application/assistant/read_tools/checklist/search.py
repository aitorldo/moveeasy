"""`search_checklist_tasks` (spec 07c §5.5, AC-06, D8, D10).

Búsqueda EN MEMORIA sobre las tareas de la mudanza resuelta (máx. 300, ya filtradas por usuario y
mudanza en la consulta). La consulta del LLM es siempre texto literal: no hay SQL, ni expresiones
regulares, ni comodines (`%`, `_`, `*` valen como cualquier otro carácter). La consulta no se
registra en ningún log.
"""

from collections.abc import Mapping
from typing import Any

from moveeasy.application.assistant.read_tools.checklist.args import (
    IntArg,
    TextArg,
    input_schema,
    normalize,
    parse_args,
)
from moveeasy.application.assistant.read_tools.checklist.listing import LIMIT_NOTE, ChecklistTool
from moveeasy.application.assistant.read_tools.checklist.support import (
    PlannerScope,
    resolve_planner,
    task_summary,
    tasks_result,
)
from moveeasy.application.assistant.tools import (
    ToolContext,
    ToolFailure,
    ToolResult,
    ToolSpec,
    ToolSuccess,
)
from moveeasy.domain.planner import ChecklistItem
from moveeasy.domain.planner_rules import sort_items

QUERY = TextArg(
    "query",
    "Palabra o frase corta a buscar en el título y la descripción de las tareas (2 a 60 "
    "caracteres). No distingue mayúsculas ni tildes.",
    min_chars=2,
    max_chars=60,
)
LIMIT = IntArg("limit", "Máximo de tareas a devolver.", 1, 10, 5)


def _rank(item: ChecklistItem, tokens: list[str]) -> int | None:
    """0 si todas las palabras están en el título; 1 si solo entre título y descripción; None si
    alguna no aparece."""
    title = normalize(item.title)
    if all(token in title for token in tokens):
        return 0
    haystack = f"{title} {normalize(item.description)}"
    return 1 if all(token in haystack for token in tokens) else None


class SearchChecklistTasks(ChecklistTool):
    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            "search_checklist_tasks",
            "Busca palabras en el título y la descripción de las tareas del checklist del usuario "
            "(sin distinguir mayúsculas ni tildes). Úsala para «¿tengo algo del banco?» o para "
            "encontrar una tarea concreta antes de pedir su detalle con get_task_details. Para "
            "listar por fase, estado o urgencia usa list_checklist_tasks; para «qué me toca esta "
            "semana», get_upcoming_tasks. No busca en las notas del usuario. No sirve para dudas "
            "sobre cómo hacer algo: eso está en la base de conocimiento." + LIMIT_NOTE,
            input_schema(QUERY, LIMIT),
        )

    async def execute(self, context: ToolContext, args: Mapping[str, Any]) -> ToolResult:
        parsed = parse_args(args, QUERY, LIMIT)
        if isinstance(parsed, ToolFailure):
            return parsed
        scope = await resolve_planner(self._moves, self._planners, self._calendar, context)
        if not isinstance(scope, PlannerScope):
            if isinstance(scope, ToolSuccess):
                return ToolSuccess(
                    {**scope.data, "total_matching": 0, "returned": 0, "items": []}, total=0
                )
            return scope
        tokens = parsed["query"].split()
        items = await self._items.list_items(context.user_id, scope.move.id)
        ranked = [
            (rank, position, item)
            for position, item in enumerate(sort_items(items))
            if (rank := _rank(item, tokens)) is not None
        ]
        ranked.sort(key=lambda entry: (entry[0], entry[1]))  # título primero, luego orden estándar
        rows = [task_summary(item, scope.today) for _, _, item in ranked]
        return tasks_result({"has_planner": True}, rows, parsed["limit"], self._limits)
