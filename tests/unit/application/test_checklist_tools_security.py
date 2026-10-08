"""Seguridad y recursos de las herramientas del checklist (spec 07c §7, AC-07, AC-09, AC-14, A04).

Complementa los tests de cada herramienta: aquí, lo transversal (todas las herramientas a la vez).
"""

import json
import logging
import time
from uuid import uuid4

import pytest

from moveeasy.application.assistant.read_tools.checklist.details import GetTaskDetails
from moveeasy.application.assistant.read_tools.checklist.listing import (
    GetUpcomingTasks,
    ListChecklistTasks,
)
from moveeasy.application.assistant.read_tools.checklist.overview import GetMoveOverview
from moveeasy.application.assistant.read_tools.checklist.search import SearchChecklistTasks
from moveeasy.application.assistant.tools import ToolFailure, ToolFailureCode, ToolSuccess
from moveeasy.domain.planner_rules import compute_progress
from tests.unit.application.checklist_tools_world import ChecklistWorld, context, days

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def all_tools(w: ChecklistWorld):
    return [
        GetMoveOverview(w.moves, w.planners, w.items, w.calendar),
        ListChecklistTasks(w.moves, w.planners, w.items, w.calendar, w.limits),
        GetUpcomingTasks(w.moves, w.planners, w.items, w.calendar, w.limits),
        GetTaskDetails(w.moves, w.planners, w.items, w.catalog, w.calendar),
        SearchChecklistTasks(w.moves, w.planners, w.items, w.calendar, w.limits),
    ]


MINIMAL_ARGS = {
    "get_move_overview": {},
    "list_checklist_tasks": {},
    "get_upcoming_tasks": {},
    "get_task_details": {"task_id": str(uuid4())},
    "search_checklist_tasks": {"query": "banco"},
}


async def full_world(n: int = 300) -> ChecklistWorld:
    w = ChecklistWorld()
    move = await w.move()
    w.planner(move, days(45))
    for i in range(n):
        w.task(move, template_id=f"t{i}", title=f"Tarea {i:03d} del banco", due=days(i % 40 - 5),
               description="Descripción larga " * 10)  # fmt: skip
    return w


@pytest.mark.parametrize("name", sorted(MINIMAL_ARGS))
async def test_every_tool_rejects_user_id_and_move_id_and_unknown_arguments(name):
    w = await full_world(3)
    tool = next(t for t in all_tools(w) if t.spec.name == name)
    for extra in ({"user_id": str(uuid4())}, {"move_id": str(uuid4())}, {"x": 1}):
        result = await tool.execute(context(), {**MINIMAL_ARGS[name], **extra})
        assert isinstance(result, ToolFailure) and result.code is ToolFailureCode.INVALID_ARGS


@pytest.mark.parametrize("name", sorted(MINIMAL_ARGS))
async def test_every_tool_survives_hostile_and_non_dict_like_arguments_without_raising(name):
    w = await full_world(3)
    tool = next(t for t in all_tools(w) if t.spec.name == name)
    for bad in (
        {"limit": {"$gt": 0}}, {"limit": [1]}, {"phase": None}, {"query": {"a": 1}},
        {"task_id": {"a": 1}}, {"within_days": float("nan")}, {"only_custom": "true"},
        {"query": "\x00\x00"}, {"query": "ñ" * 10_000}, {"task_id": "‮" * 40},
    ):  # fmt: skip
        result = await tool.execute(context(), bad)
        assert isinstance(result, ToolSuccess | ToolFailure)


async def test_a04_the_300_task_cap_is_handled_quickly_by_every_tool_with_bounded_output():
    w = await full_world(300)
    started = time.monotonic()
    for tool in all_tools(w):
        result = await tool.execute(context(), MINIMAL_ARGS[tool.spec.name])
        assert isinstance(result, ToolSuccess), tool.spec.name
        assert len(json.dumps(result.data, ensure_ascii=False)) <= w.limits.max_result_chars + 200
    assert time.monotonic() - started < 5  # cota gruesa de recursos, no de rendimiento fino


async def test_a04_listing_300_tasks_reports_the_real_total_and_a_consistent_cut():
    w = await full_world(300)
    result = await ListChecklistTasks(w.moves, w.planners, w.items, w.calendar, w.limits).execute(
        context(), {"limit": 30}
    )
    assert isinstance(result, ToolSuccess) and result.truncated is True
    assert result.data["total_matching"] == 300 == result.total
    assert result.data["returned"] == len(result.data["items"]) <= 30
    due = [i["due_date"] for i in result.data["items"]]
    assert due == sorted(due)  # el prefijo del orden estándar: lo más urgente


async def test_d8_search_over_300_tasks_treats_the_query_as_text_and_respects_the_limit():
    w = await full_world(300)
    tool = SearchChecklistTasks(w.moves, w.planners, w.items, w.calendar, w.limits)
    result = await tool.execute(context(), {"query": "banco", "limit": 10})
    assert isinstance(result, ToolSuccess) and result.data["total_matching"] == 300
    assert len(result.data["items"]) <= 10 and result.truncated is True
    for literal in ("'; DROP TABLE checklist_items;--", "%banco%", "banco\\", "[a-z]+"):
        found = await tool.execute(context(), {"query": literal})
        assert isinstance(found, ToolSuccess) and found.data["total_matching"] == 0


@pytest.mark.parametrize("query", ["BANCO", "bancó", "ＢＡＮＣＯ", "bánco", "Ｂanco"])
async def test_d8_unicode_variants_normalise_to_the_same_search(query):
    w = ChecklistWorld()
    move = await w.move()
    w.planner(move, days(40))
    w.task(move, template_id="a", title="Avisa al banco")
    tool = SearchChecklistTasks(w.moves, w.planners, w.items, w.calendar, w.limits)
    result = await tool.execute(context(), {"query": query})
    assert isinstance(result, ToolSuccess) and result.data["total_matching"] == 1


async def test_the_tools_keep_no_state_between_calls_so_nothing_leaks_between_requests():
    w = await full_world(5)
    for tool in all_tools(w):
        before = dict(vars(tool))
        first = await tool.execute(context(), MINIMAL_ARGS[tool.spec.name])
        second = await tool.execute(context(), MINIMAL_ARGS[tool.spec.name])
        assert vars(tool) == before and first == second, tool.spec.name


async def test_ac09_no_tool_recomputes_dates_percentages_or_counts_differently_from_the_domain():
    w = await full_world(40)
    expected = compute_progress(list(w.store.items.values()), days(0))
    overview = (await all_tools(w)[0].execute(context(), {})).data  # type: ignore[union-attr]
    assert overview["progress"]["percent_done"] == expected.percent_done
    assert overview["overdue_count"] == expected.overdue
    listing = (await all_tools(w)[1].execute(context(), {"limit": 30})).data  # type: ignore[union-attr]
    for row in listing["items"]:
        stored = w.store.items[next(i for i in w.store.items if str(i) == row["id"])]
        assert row["days_from_today"] == (stored.due_date - days(0)).days


async def test_ac14_no_tool_logs_titles_notes_or_queries(caplog):
    w = ChecklistWorld()
    move = await w.move()
    w.planner(move, days(40))
    item = w.task(move, template_id="a", title="Título privadísimo", note="Nota privadísima")
    with caplog.at_level(logging.DEBUG):
        for tool in all_tools(w):
            args = dict(MINIMAL_ARGS[tool.spec.name])
            if tool.spec.name == "get_task_details":
                args = {"task_id": str(item.id)}
            if tool.spec.name == "search_checklist_tasks":
                args = {"query": "privadísimo"}
            await tool.execute(context(), args)
    assert "privad" not in caplog.text.lower()  # las herramientas ni siquiera registran nada
