"""`get_move_overview` (spec 07c §5.1, AC-01, AC-07, AC-09, casos límite 1-5, 17, D10)."""

import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from moveeasy.application.assistant.read_tools.checklist.overview import GetMoveOverview
from moveeasy.application.assistant.tools import ToolFailure, ToolFailureCode, ToolSuccess
from moveeasy.domain.planner import ItemStatus, MovingMode, Phase, Priority, Profile
from moveeasy.domain.planner_rules import compute_progress
from tests.unit.application.checklist_tools_world import (
    ALICE,
    BOB,
    ChecklistWorld,
    context,
    days,
)

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def tool(w: ChecklistWorld) -> GetMoveOverview:
    return GetMoveOverview(w.moves, w.planners, w.items, w.calendar)


async def run(w, args=None, **ctx):
    result = await tool(w).execute(context(**ctx), args or {})
    assert isinstance(result, ToolSuccess), result
    return result.data


async def seeded(w: ChecklistWorld, **kw):
    move = await w.move(**kw)
    w.planner(move, days(30))
    return move


# --- AC-01 ---------------------------------------------------------------------------------------


async def test_ac01_overview_returns_date_phase_progress_overdue_and_next_task():
    w = ChecklistWorld()
    move = await seeded(w, name="Mudanza a Valencia")
    w.task(move, template_id="a", status=ItemStatus.DONE, due=days(-5), phase=Phase.TWO_MONTHS)
    w.task(move, template_id="b", status=ItemStatus.SKIPPED, due=days(-4), phase=Phase.TWO_MONTHS)
    w.task(move, template_id="c", due=days(-2), phase=Phase.ONE_MONTH, title="Vencida")
    w.task(move, template_id="d", due=days(3), phase=Phase.ONE_MONTH, title="Pronto")
    w.task(move, template_id="e", due=days(20), phase=Phase.ONE_WEEK)
    data = await run(w)
    assert data["has_planner"] is True and data["move_name"] == "Mudanza a Valencia"
    assert data["move_date"] == days(30).isoformat() and data["days_until_move"] == 30
    assert data["move_status"] == "upcoming" and data["other_moves_exist"] is False
    assert data["current_phase"] == "1_month" and data["current_phase_label"] == "1 mes antes"
    assert data["progress"] == {
        "total": 5, "done": 1, "skipped": 1, "pending": 3, "percent_done": 25.0,
    }  # fmt: skip
    assert data["overdue_count"] == 1 and data["due_soon_count"] == 1
    assert data["next_task"]["title"] == "Vencida" and data["next_task"]["urgency"] == "overdue"
    assert data["next_task"]["days_from_today"] == -2


async def test_ac01_ac09_the_numbers_are_exactly_those_of_the_domain_progress():
    w = ChecklistWorld()
    move = await seeded(w)
    for n in range(7):
        w.task(
            move,
            template_id=f"t{n}",
            due=days(n - 3),
            phase=[Phase.ONE_MONTH, Phase.ONE_WEEK][n % 2],
            status=[ItemStatus.PENDING, ItemStatus.DONE, ItemStatus.SKIPPED][n % 3],
        )
    data = await run(w)
    expected = compute_progress(list(w.store.items.values()), days(0))
    assert data["progress"]["percent_done"] == expected.percent_done
    assert data["progress"]["total"] == expected.total
    assert data["overdue_count"] == expected.overdue
    assert [p["phase"] for p in data["by_phase"]] == [
        p.phase.value for p in expected.by_phase if p.total > 0
    ]
    for shown, real in zip(
        data["by_phase"], [p for p in expected.by_phase if p.total], strict=True
    ):
        assert (shown["total"], shown["done"]) == (real.total, real.done)
        assert shown["pending"] == real.total - real.done - real.skipped


async def test_ac09_by_phase_counts_overdue_per_phase_and_skips_empty_phases():
    w = ChecklistWorld()
    move = await seeded(w)
    w.task(move, template_id="a", due=days(-1), phase=Phase.ONE_MONTH)
    w.task(move, template_id="b", due=days(5), phase=Phase.ONE_MONTH)
    data = await run(w)
    assert data["by_phase"] == [
        {
            "phase": "1_month",
            "phase_label": "1 mes antes",
            "total": 2,
            "done": 0,
            "pending": 2,
            "overdue": 1,
        }
    ]


async def test_d7_the_profile_is_never_exposed():
    w = ChecklistWorld()
    move = await w.move()
    w.planner(
        move,
        days(30),
        Profile(has_pets=True, has_school_children=True, moving_mode=MovingMode.SELF),
    )
    w.task(move, template_id="a")
    text = json.dumps(await run(w))
    for secret in ("profile", "has_pets", "has_school_children", "moving_mode", "mascota", "self"):
        assert secret not in text


# --- Casos límite --------------------------------------------------------------------------------


async def test_case2_a_new_planner_has_everything_pending_and_zero_percent():
    w = ChecklistWorld()
    move = await seeded(w)
    for n in range(3):
        w.task(move, template_id=f"t{n}", due=days(10 + n))
    data = await run(w)
    assert data["progress"] == {
        "total": 3,
        "done": 0,
        "skipped": 0,
        "pending": 3,
        "percent_done": 0.0,
    }
    assert data["overdue_count"] == 0


async def test_case3_all_done_or_skipped_gives_100_or_zero_without_dividing_by_zero():
    w = ChecklistWorld()
    move = await seeded(w)
    w.task(move, template_id="a", status=ItemStatus.DONE)
    w.task(move, template_id="b", status=ItemStatus.SKIPPED)
    assert (await run(w))["progress"]["percent_done"] == 100.0
    w2 = ChecklistWorld()
    move2 = await seeded(w2)
    w2.task(move2, template_id="a", status=ItemStatus.SKIPPED)
    data = await run(w2)
    assert data["progress"]["percent_done"] == 0.0 and data["next_task"] is None


@pytest.mark.parametrize(
    ("offset", "status", "phase"),
    [
        (0, "today", "d_day"),
        (1, "upcoming", "1_week"),
        (-1, "past", "after"),
        (-40, "past", "after"),
    ],
)
async def test_case4_move_today_tomorrow_and_past(offset, status, phase):
    w = ChecklistWorld()
    move = await w.move()
    w.planner(move, days(offset))
    w.task(move, template_id="a")
    data = await run(w)
    assert (data["days_until_move"], data["move_status"], data["current_phase"]) == (
        offset,
        status,
        phase,
    )


async def test_case5_compressed_and_rescheduled_tasks_show_in_the_next_task():
    w = ChecklistWorld()
    move = await seeded(w)
    w.task(move, template_id="a", due=days(0), compressed=True)
    data = await run(w)
    assert data["next_task"]["compressed"] is True


# --- D10: alcance por mudanza ------------------------------------------------------------------


async def test_d10_without_moves_the_overview_says_there_is_no_planner():
    w = ChecklistWorld()
    data = await run(w)
    assert data == {"has_planner": False, "other_moves_exist": False, "app_link": "planner"}


async def test_d10_a_move_without_planner_says_so_and_reports_other_moves():
    w = ChecklistWorld()
    await w.move()
    assert await run(w) == {"has_planner": False, "other_moves_exist": False, "app_link": "planner"}
    w2 = ChecklistWorld()
    await w2.move()
    await w2.move(newer_by_days=1)
    assert (await run(w2))["other_moves_exist"] is True


async def test_ac08b_other_moves_exist_is_correct_with_one_and_with_two_moves():
    w = ChecklistWorld()
    first = await seeded(w)
    assert (await run(w))["other_moves_exist"] is False
    second = await w.move(newer_by_days=1)
    w.planner(second, days(60))
    assert (await run(w))["other_moves_exist"] is True
    assert first.id != second.id


async def test_d10_it_uses_the_move_on_screen_or_otherwise_the_latest_one():
    w = ChecklistWorld()
    old = await w.move(name="Vieja")
    new = await w.move(name="Nueva", newer_by_days=2)
    w.planner(old, days(10))
    w.planner(new, days(50))
    w.task(old, template_id="a", title="De la vieja")
    w.task(new, template_id="b", title="De la nueva")
    assert (await run(w))["move_name"] == "Nueva"  # la última modificada
    on_screen = await run(w, default_move_id=old.id)
    assert on_screen["move_name"] == "Vieja" and on_screen["days_until_move"] == 10
    assert on_screen["next_task"]["title"] == "De la vieja"


async def test_ac08_a_user_never_sees_the_planner_of_somebody_else():
    w = ChecklistWorld()
    alice_move = await seeded(w, name="De Alice")
    w.task(alice_move, template_id="a", title="Secreto de Alice")
    data = await run(w, user=BOB)
    assert data == {"has_planner": False, "other_moves_exist": False, "app_link": "planner"}
    assert "Alice" not in json.dumps(data)


async def test_ac08_reads_are_filtered_by_owner_and_move_in_the_query():
    w = ChecklistWorld()
    move = await seeded(w)
    w.task(move, template_id="a")
    await run(w)
    kinds = [c[0] for c in w.forget_calls()]
    assert kinds == ["moves.list_by_owner", "planners.get", "checklist.list_items"]


# --- Argumentos y esquema (AC-07, AC-12) ------------------------------------------------------


async def test_ac07_no_arguments_are_accepted_not_even_user_id_or_move_id():
    w = ChecklistWorld()
    await seeded(w)
    for extra in ({"user_id": str(ALICE)}, {"move_id": str(uuid4())}, {"x": 1}):
        result = await tool(w).execute(context(), extra)
        assert isinstance(result, ToolFailure) and result.code is ToolFailureCode.INVALID_ARGS


def test_ac12_the_schema_is_closed_empty_and_has_no_user_id_or_move_id():
    spec = tool(ChecklistWorld()).spec
    assert spec.input_schema == {
        "type": "object", "properties": {}, "required": [], "additionalProperties": False,
    }  # fmt: skip
    assert spec.name == "get_move_overview" and "calcules" in spec.description


# --- Zona horaria (caso 17) -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("moment", "days_until"),
    [
        (datetime(2026, 10, 8, 21, 59, tzinfo=UTC), 30),  # 23:59 en Madrid
        (datetime(2026, 10, 8, 22, 1, tzinfo=UTC), 29),  # 00:01 del día siguiente
    ],
)
async def test_case17_today_comes_from_the_clock_in_the_planner_timezone(moment, days_until):
    w = ChecklistWorld()
    w.clock.current = moment
    move = await w.move()
    w.planner(move, days(30))
    w.task(move, template_id="a", due=days(0), priority=Priority.NORMAL)
    assert (await run(w))["days_until_move"] == days_until
