"""API del planificador (spec 09 §6, CA-1..CA-10, CA-13 y casos límite). App real + Postgres."""

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from moveeasy.application.errors import StorageUnavailableError  # noqa: F401
from tests.integration.auth.conftest import BASE
from tests.integration.planner.conftest import *  # noqa: F403

pytestmark = pytest.mark.anyio
TODAY = datetime.now(UTC).date()
FAR = (TODAY + timedelta(days=70)).isoformat()


def date_in(days: int) -> str:
    return (TODAY + timedelta(days=days)).isoformat()


async def planner_body(**over):
    return {"move_date": FAR, "profile": {}, **over}


async def create(user, move_id=None, **over):
    move_id = move_id or await user.make_move("Mudanza")
    response = await user.put(f"/moves/{move_id}/planner", await planner_body(**over))
    assert response.status_code == 201, response.text
    return move_id, response.json()


async def items_of(user, move_id, **params):
    r = await user.get(f"/moves/{move_id}/planner/items", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def by_template(items, template_id):
    return next(i for i in items if i["template_id"] == template_id)


# --- Autenticación (CA-8) ---------------------------------------------------------------------

ROUTES = [
    ("PUT", "", {"move_date": FAR}),
    ("GET", "", None),
    ("DELETE", "", None),
    ("GET", "/items", None),
    ("POST", "/items", {"title": "x", "due_date": FAR}),
    ("PATCH", f"/items/{uuid4()}", {"note": "x"}),
    ("DELETE", f"/items/{uuid4()}", None),
    ("POST", "/regenerate", None),
    ("GET", "/progress", None),
]


@pytest.mark.parametrize(("method", "suffix", "body"), ROUTES)
async def test_ca8_every_endpoint_requires_authentication(client, alice, method, suffix, body):
    move_id = await alice.make_move()
    r = await client.request(method, f"{BASE}/moves/{move_id}/planner{suffix}", json=body)
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHORIZED"


# --- CA-1: crear ----------------------------------------------------------------------------


async def test_ca1_put_creates_the_planner_and_the_checklist_in_the_five_phases(alice):
    move_id = await alice.make_move()
    r = await alice.put(f"/moves/{move_id}/planner", {"move_date": FAR})
    assert r.status_code == 201
    body = r.json()
    assert body["applied"] is True and body["planner"]["version"] == 1
    assert body["planner"]["move_date"] == FAR and body["planner"]["move_id"] == move_id
    summary = body["summary"]
    assert summary["created"] > 30 and (summary["updated"], summary["removed"]) == (0, 0)
    items = await items_of(alice, move_id)
    assert len(items) == summary["created"]
    assert {i["phase"] for i in items} == {"2_months", "1_month", "1_week", "d_day", "after"}
    assert all(i["status"] == "pending" and not i["is_custom"] for i in items)
    again = await alice.get(f"/moves/{move_id}/planner")
    assert again.status_code == 200 and again.json()["profile"]["moving_mode"] == "unknown"


async def test_ca2_the_checklist_is_deterministic_for_the_same_input(alice, bob):
    a_move, _ = await create(alice)
    b_move, _ = await create(bob)
    key = lambda items: [(i["template_id"], i["due_date"], i["phase"]) for i in items]  # noqa: E731
    assert key(await items_of(alice, a_move)) == key(await items_of(bob, b_move))


async def test_ca3_short_notice_compresses_to_today_without_changing_phase(alice):
    move_id, _ = await create(alice, move_date=date_in(10))
    items = await items_of(alice, move_id)
    reserve = by_template(items, "reservar-empresa")
    assert (reserve["due_date"], reserve["compressed"], reserve["phase"]) == (
        TODAY.isoformat(), True, "2_months",
    )  # fmt: skip
    assert by_template(items, "entregar-llaves")["compressed"] is False


async def test_ca1_the_profile_personalises_the_checklist(alice):
    profile = {"moving_mode": "company", "has_pets": True, "change_municipality": True}
    move_id, _ = await create(alice, profile=profile, move_date=date_in(10))
    ids = {i["template_id"] for i in await items_of(alice, move_id)}
    assert {"veterinario-mascotas", "empadronamiento", "confirmar-con-empresa"} <= ids
    assert "reservar-furgoneta" not in ids


# --- Validación (casos 1, 9, 13) ----------------------------------------------------------------


@pytest.mark.parametrize("days", [-1, 731])
async def test_case1_dates_outside_the_range_are_422_invalid_move_date(alice, days):
    move_id = await alice.make_move()
    r = await alice.put(f"/moves/{move_id}/planner", {"move_date": date_in(days)})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_MOVE_DATE"
    assert (await alice.get(f"/moves/{move_id}/planner")).status_code == 404


@pytest.mark.parametrize("days", [0, 1, 730])
async def test_case1_dates_at_the_boundaries_are_accepted(alice, days):
    move_id = await alice.make_move()
    r = await alice.put(f"/moves/{move_id}/planner", {"move_date": date_in(days)})
    assert r.status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"move_date": "no-es-fecha"},
        {"move_date": FAR, "owner_id": str(uuid4())},
        {"move_date": FAR, "profile": {"moving_mode": "volando"}},
        {"move_date": FAR, "profile": {"has_pets": "yes"}},
        {"move_date": FAR, "profile": {"has_pets": 1}},
        {"move_date": FAR, "profile": {"notes": "texto libre"}},
        {"move_date": FAR, "profile": {"children_names": ["Ana"]}},
        {"move_date": FAR, "expected_version": 0},
        {"move_date": FAR, "expected_version": "uno"},
    ],
)
async def test_the_request_schema_is_strict(alice, body):
    move_id = await alice.make_move()
    r = await alice.put(f"/moves/{move_id}/planner", body)
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_case9_ca9_version_rules(alice):
    move_id, created = await create(alice)
    path = f"/moves/{move_id}/planner"
    r = await alice.put(path, {"move_date": FAR})
    assert (
        r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    )  # sin expected_version
    ok = await alice.put(path, {"move_date": FAR, "expected_version": 1})
    assert ok.status_code == 200 and ok.json()["planner"]["version"] == 2
    stale = await alice.put(path, {"move_date": FAR, "expected_version": 1})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "VERSION_CONFLICT"
    other = await alice.make_move("Otra")
    wrong = await alice.put(f"/moves/{other}/planner", {"move_date": FAR, "expected_version": 3})
    assert wrong.status_code == 409  # la mudanza aún no tiene planificador


async def test_ca9_two_concurrent_updates_with_the_same_version_do_not_overwrite_each_other(alice):
    move_id, _ = await create(alice)
    path = f"/moves/{move_id}/planner"
    bodies = [
        {"move_date": FAR, "expected_version": 1, "profile": {"has_pets": True}},
        {"move_date": FAR, "expected_version": 1, "profile": {"needs_storage": True}},
        {"move_date": FAR, "expected_version": 1, "profile": {"has_school_children": True}},
    ]
    results = await asyncio.gather(*(alice.put(path, b) for b in bodies))
    codes = sorted(r.status_code for r in results)
    assert codes == [200, 409, 409]
    saved = (await alice.get(path)).json()
    assert saved["version"] == 2
    winner = next(b for b, r in zip(bodies, results, strict=True) if r.status_code == 200)
    assert saved["profile"] == {**saved["profile"], **winner["profile"]}  # lo que guardó el ganador


# --- Vista previa y reconciliación (CA-4, casos 6-8) ---------------------------------------------


async def test_dry_run_reports_the_effect_and_saves_nothing(alice):
    move_id, _ = await create(alice)
    before = await items_of(alice, move_id)
    r = await alice.put(
        f"/moves/{move_id}/planner?dry_run=true",
        {"move_date": FAR, "expected_version": 1, "profile": {"has_pets": True}},
    )
    assert r.status_code == 200 and r.json()["applied"] is False
    assert r.json()["summary"]["created"] == 3  # veterinario, mascotas-dia-d y chip-mascotas
    assert await items_of(alice, move_id) == before
    assert (await alice.get(f"/moves/{move_id}/planner")).json()["version"] == 1


async def test_dry_run_on_a_new_planner_does_not_create_it(alice):
    move_id = await alice.make_move()
    r = await alice.put(f"/moves/{move_id}/planner?dry_run=true", {"move_date": FAR})
    assert r.status_code == 200 and r.json()["summary"]["created"] > 30
    assert (await alice.get(f"/moves/{move_id}/planner")).status_code == 404


async def test_ca4_case6_changing_the_date_respects_everything_the_user_did(alice):
    move_id, _ = await create(alice)
    base = f"/moves/{move_id}/planner"
    items = await items_of(alice, move_id)
    done = by_template(items, "triaje-y-venta")
    skipped = by_template(items, "reenvio-postal")
    moved = by_template(items, "reservar-empresa")
    free = by_template(items, "embalar-resto")
    await alice.patch(f"{base}/items/{done['id']}", {"status": "done"})
    await alice.patch(f"{base}/items/{skipped['id']}", {"status": "skipped"})
    new_due = date_in(3)
    await alice.patch(f"{base}/items/{moved['id']}", {"due_date": new_due})
    custom = (
        await alice.post(f"{base}/items", {"title": "Llamar al casero", "due_date": date_in(30)})
    ).json()

    later = (TODAY + timedelta(days=84)).isoformat()
    r = await alice.put(base, {"move_date": later, "expected_version": 1})
    assert r.status_code == 200 and r.json()["summary"]["updated"] > 0

    after = {i["id"]: i for i in await items_of(alice, move_id)}
    assert (
        after[done["id"]]["status"] == "done" and after[done["id"]]["due_date"] == done["due_date"]
    )
    assert after[skipped["id"]]["status"] == "skipped"
    assert after[moved["id"]]["due_date"] == new_due and after[moved["id"]]["due_date_overridden"]
    assert after[custom["id"]]["title"] == "Llamar al casero"
    shifted = date.fromisoformat(free["due_date"]) + timedelta(days=14)
    assert after[free["id"]]["due_date"] == shifted.isoformat()


async def test_ca4_case7_removing_a_condition_drops_pending_tasks_but_keeps_done_ones(alice):
    move_id, _ = await create(alice, profile={"has_pets": True})
    base = f"/moves/{move_id}/planner"
    items = await items_of(alice, move_id)
    pending, done = by_template(items, "veterinario-mascotas"), by_template(items, "mascotas-dia-d")
    await alice.patch(f"{base}/items/{done['id']}", {"status": "done"})
    r = await alice.put(base, {"move_date": FAR, "expected_version": 1, "profile": {}})
    assert r.json()["summary"]["removed"] == 2  # veterinario + chip (pendientes)
    ids = {i["id"] for i in await items_of(alice, move_id)}
    assert pending["id"] not in ids and done["id"] in ids


async def test_ca4_case8_regenerating_twice_changes_nothing(alice):
    move_id, _ = await create(alice)
    first = await alice.post(f"/moves/{move_id}/planner/regenerate")
    second = await alice.post(f"/moves/{move_id}/planner/regenerate")
    assert first.status_code == second.status_code == 200
    assert (second.json()["summary"]["created"], second.json()["summary"]["updated"],
            second.json()["summary"]["removed"]) == (0, 0, 0)  # fmt: skip
    assert second.json()["planner"]["version"] == 3


async def test_case5_calculating_boxes_and_regenerating_adds_the_dependent_tasks(alice):
    move_id, _ = await create(alice)
    assert "proteccion-fragiles" not in {i["template_id"] for i in await items_of(alice, move_id)}
    kitchen = await alice.make_room(move_id, "Cocina", "cocina")
    await alice.make_item(kitchen, "vaso_copa", 12)  # frágil: el plan de cajas lo reflejará
    r = await alice.post(f"/moves/{move_id}/planner/regenerate")
    assert r.status_code == 200 and r.json()["summary"]["created"] >= 1
    items = await items_of(alice, move_id)
    assert by_template(items, "proteccion-fragiles")["app_link"] == "box_estimate"


# --- Listar, editar (CA-5, casos 10-12, 17-18) -------------------------------------------------


async def test_list_filters_are_combinable_and_validated(alice):
    move_id, _ = await create(alice, move_date=date_in(10))
    one_week = await items_of(alice, move_id, phase="1_week")
    assert one_week and all(i["phase"] == "1_week" for i in one_week)
    soon = await items_of(alice, move_id, urgency="due_soon", status="pending")
    assert soon and all(i["urgency"] == "due_soon" for i in soon)
    dates = [i["due_date"] for i in await items_of(alice, move_id)]
    assert dates == sorted(dates)
    for bad in ({"phase": "1_year"}, {"status": "hecho"}, {"urgency": "ya"}):
        r = await alice.get(f"/moves/{move_id}/planner/items", params=bad)
        assert r.status_code == 422


async def test_ca5_case10_marking_done_sets_completed_at_and_it_persists(alice):
    move_id, _ = await create(alice)
    base = f"/moves/{move_id}/planner"
    item = by_template(await items_of(alice, move_id), "reenvio-postal")
    done = await alice.patch(f"{base}/items/{item['id']}", {"status": "done"})
    assert done.status_code == 200
    assert done.json()["completed_at"] is not None and done.json()["urgency"] is None
    assert by_template(await items_of(alice, move_id), "reenvio-postal")["status"] == "done"
    back = await alice.patch(f"{base}/items/{item['id']}", {"status": "pending"})
    assert back.json()["completed_at"] is None and back.json()["urgency"] is not None


async def test_case11_rescheduling_validates_the_range(alice):
    move_id, _ = await create(alice)
    base = f"/moves/{move_id}/planner"
    item = by_template(await items_of(alice, move_id), "reservar-empresa")
    ok = await alice.patch(f"{base}/items/{item['id']}", {"due_date": date_in(130)})
    assert ok.status_code == 200 and ok.json()["due_date_overridden"] is True
    for bad in (date_in(-1), date_in(131)):
        r = await alice.patch(f"{base}/items/{item['id']}", {"due_date": bad})
        assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_DUE_DATE"
    reset = await alice.patch(f"{base}/items/{item['id']}", {"reset_due_date": True})
    assert reset.json()["due_date"] == item["due_date"] and not reset.json()["due_date_overridden"]


@pytest.mark.parametrize(
    "body",
    [{}, {"status": None}, {"status": "hecho"}, {"note": None}, {"due_date": None},
     {"due_date": "ayer"}, {"note": "x" * 2001}, {"title": "no se edita"}, {"template_id": "x"},
     {"is_custom": True}, {"owner_id": str(uuid4())}, {"phase": "after"}],
)  # fmt: skip
async def test_patch_schema_is_strict_and_only_exposes_editable_fields(alice, body):
    move_id, _ = await create(alice)
    item = by_template(await items_of(alice, move_id), "reenvio-postal")
    r = await alice.patch(f"/moves/{move_id}/planner/items/{item['id']}", body)
    assert r.status_code == 422


async def test_ca10_case13_hostile_notes_are_stored_as_plain_text(alice):
    move_id, _ = await create(alice)
    base = f"/moves/{move_id}/planner"
    item = by_template(await items_of(alice, move_id), "reenvio-postal")
    note = '<script>alert("x")</script> & 🍷 ñ\n\x00fin'
    r = await alice.patch(f"{base}/items/{item['id']}", {"note": note})
    assert r.status_code == 200
    assert (
        r.json()["note"] == '<script>alert("x")</script> & 🍷 ñ fin'
    )  # control saneado, marcado literal
    assert "application/json" in r.headers["content-type"]
    cleared = await alice.patch(f"{base}/items/{item['id']}", {"note": "   "})
    assert cleared.json()["note"] == ""
    for bad in ("x" * 281, "x" * 2000):
        assert (await alice.patch(f"{base}/items/{item['id']}", {"note": bad})).status_code == 422


# --- Tareas personalizadas (CA-6, casos 12-14) ---------------------------------------------------


async def test_ca6_custom_tasks_are_created_edited_and_deleted(alice):
    move_id, _ = await create(alice)
    base = f"/moves/{move_id}/planner"
    r = await alice.post(
        f"{base}/items", {"title": "  Pedir cita <b>médico</b>  ", "due_date": date_in(65)}
    )
    assert r.status_code == 201
    item = r.json()
    assert (
        item["title"] == "Pedir cita <b>médico</b>"
        and item["is_custom"]
        and item["template_id"] is None
    )
    assert item["phase"] == "1_week" and item["status"] == "pending"
    moved = await alice.patch(f"{base}/items/{item['id']}", {"due_date": date_in(75), "note": "ok"})
    assert moved.json()["phase"] == "after" and moved.json()["note"] == "ok"
    assert (await alice.delete(f"{base}/items/{item['id']}")).status_code == 204
    assert item["id"] not in {i["id"] for i in await items_of(alice, move_id)}
    assert (await alice.delete(f"{base}/items/{item['id']}")).status_code == 404


@pytest.mark.parametrize("title", ["", "   ", "\x00\n", "x" * 121, "x" * 2001])
async def test_case13_invalid_custom_titles_are_422(alice, title):
    move_id, _ = await create(alice)
    r = await alice.post(f"/moves/{move_id}/planner/items", {"title": title, "due_date": FAR})
    assert r.status_code == 422


async def test_case11_custom_dates_must_be_in_range(alice):
    move_id, _ = await create(alice)
    for bad in (date_in(-1), date_in(131)):
        r = await alice.post(f"/moves/{move_id}/planner/items", {"title": "t", "due_date": bad})
        assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_DUE_DATE"


async def test_case14_the_custom_task_limit_is_a_409(make_env, make_user):
    env = make_env(max_planner_custom_items=2)
    alice = await make_user(env, "limit@example.com")
    move_id, _ = await create(alice)
    path = f"/moves/{move_id}/planner/items"
    for n in range(2):
        assert (await alice.post(path, {"title": f"t{n}", "due_date": FAR})).status_code == 201
    r = await alice.post(path, {"title": "una más", "due_date": FAR})
    assert r.status_code == 409 and r.json()["error"]["code"] == "LIMIT_REACHED"
    assert sum(1 for i in await items_of(alice, move_id) if i["is_custom"]) == 2


async def test_case14_the_total_limit_also_blocks_the_generation_itself(make_env, make_user):
    env = make_env(max_planner_items=20)
    alice = await make_user(env, "total@example.com")
    move_id = await alice.make_move()
    r = await alice.put(f"/moves/{move_id}/planner", {"move_date": FAR})
    assert r.status_code == 409 and r.json()["error"]["code"] == "LIMIT_REACHED"
    assert (await alice.get(f"/moves/{move_id}/planner")).status_code == 404  # nada a medias


async def test_case12_template_tasks_cannot_be_deleted_only_skipped(alice):
    move_id, _ = await create(alice)
    base = f"/moves/{move_id}/planner"
    item = by_template(await items_of(alice, move_id), "reenvio-postal")
    r = await alice.delete(f"{base}/items/{item['id']}")
    assert r.status_code == 422 and r.json()["error"]["code"] == "TEMPLATE_ITEM_NOT_DELETABLE"
    skipped = await alice.patch(f"{base}/items/{item['id']}", {"status": "skipped"})
    assert skipped.status_code == 200 and skipped.json()["status"] == "skipped"


# --- Progreso (CA-7, caso 16) --------------------------------------------------------------------


async def test_ca7_progress_is_consistent_with_the_items(alice):
    move_id, _ = await create(alice, move_date=date_in(10))
    base = f"/moves/{move_id}/planner"
    items = await items_of(alice, move_id)
    await alice.patch(f"{base}/items/{items[0]['id']}", {"status": "done"})
    await alice.patch(f"{base}/items/{items[1]['id']}", {"status": "skipped"})
    p = (await alice.get(f"{base}/progress")).json()
    assert (p["total"], p["done"], p["skipped"]) == (len(items), 1, 1)
    assert p["percent_done"] == round(100 / (len(items) - 1), 1)
    assert sum(ph["total"] for ph in p["by_phase"]) == len(items)
    assert [ph["phase"] for ph in p["by_phase"]] == [
        "2_months",
        "1_month",
        "1_week",
        "d_day",
        "after",
    ]
    assert len(p["next_pending"]) == 5 and all(n["status"] == "pending" for n in p["next_pending"])
    assert p["overdue"] == 0


async def test_case16_percent_is_zero_when_everything_is_skipped(alice):
    move_id, _ = await create(alice)
    base = f"/moves/{move_id}/planner"
    for item in await items_of(alice, move_id):
        await alice.patch(f"{base}/items/{item['id']}", {"status": "skipped"})
    assert (await alice.get(f"{base}/progress")).json()["percent_done"] == 0.0


# --- Dos usuarios (CA-8, caso 15) -----------------------------------------------------------------


async def test_ca8_another_user_gets_the_same_404_as_for_a_nonexistent_move(alice, bob):
    move_id, _ = await create(alice)
    item = (await items_of(alice, move_id))[0]
    unknown = str(uuid4())
    base, ghost = f"/moves/{move_id}/planner", f"/moves/{unknown}/planner"
    calls = [
        ("get", "", None), ("get", "/items", None), ("get", "/progress", None),
        ("post", "/regenerate", None), ("delete", "", None),
        ("post", "/items", {"title": "t", "due_date": FAR}),
        ("patch", f"/items/{item['id']}", {"note": "hack"}),
        ("delete", f"/items/{item['id']}", None),
        ("put", "", {"move_date": FAR, "expected_version": 1}),
    ]  # fmt: skip
    for method, suffix, body in calls:
        fn = getattr(bob, method)
        kwargs = {} if body is None else {"json": body}
        foreign = await fn(f"{base}{suffix}", **kwargs)
        missing = await fn(f"{ghost}{suffix}", **kwargs)
        assert foreign.status_code == missing.status_code == 404, (method, suffix)
        assert foreign.json() == missing.json(), (method, suffix)
        assert foreign.json()["error"]["code"] == "NOT_FOUND"
    # nada cambió para Alice
    assert (await alice.get(base)).json()["version"] == 1
    assert (await items_of(alice, move_id))[0]["note"] == ""


async def test_ca8_an_item_of_one_planner_is_not_reachable_through_another_move(alice, bob):
    a_move, _ = await create(alice)
    b_move, _ = await create(bob)
    foreign = (await items_of(alice, a_move))[0]
    r = await bob.patch(f"/moves/{b_move}/planner/items/{foreign['id']}", {"note": "x"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    own_other = await alice.make_move("Otra")
    await create(alice, own_other)
    r2 = await alice.patch(f"/moves/{own_other}/planner/items/{foreign['id']}", {"note": "x"})
    assert r2.status_code == 404


async def test_case15_my_move_without_planner_is_planner_not_found(alice):
    move_id = await alice.make_move()
    for method, suffix in (
        ("get", ""),
        ("get", "/progress"),
        ("post", "/regenerate"),
        ("delete", ""),
    ):
        r = await getattr(alice, method)(f"/moves/{move_id}/planner{suffix}")
        assert r.status_code == 404 and r.json()["error"]["code"] == "PLANNER_NOT_FOUND", suffix
    assert await items_of(alice, move_id) == []


# --- Borrado (D9) ---------------------------------------------------------------------


async def test_d9_deleting_the_planner_removes_it_and_its_tasks(alice, sql):
    move_id, _ = await create(alice)
    assert (await alice.delete(f"/moves/{move_id}/planner")).status_code == 204
    assert (await alice.get(f"/moves/{move_id}/planner")).status_code == 404
    assert await items_of(alice, move_id) == []
    assert (await alice.delete(f"/moves/{move_id}/planner")).status_code == 404
    assert (await alice.get(f"/moves/{move_id}")).status_code == 200  # la mudanza sigue


async def test_d9_deleting_the_move_deletes_the_planner_in_cascade(alice, engine):
    move_id, _ = await create(alice)
    assert (await alice.delete(f"/moves/{move_id}")).status_code == 204
    from sqlalchemy import text

    async with engine.connect() as conn:
        for table in ("planners", "checklist_items"):
            query = text(f"SELECT count(*) FROM moveeasy.{table}")  # noqa: S608
            count = (await conn.execute(query)).scalar_one()
            assert count == 0


# --- Límites de peticiones (§6) ------------------------------------------------------------------


async def test_regenerate_and_upsert_share_a_low_per_user_limit_and_return_429(make_env, make_user):
    env = make_env(rate_limit_planner_regenerate="3/minute")
    alice = await make_user(env, "rate@example.com")
    move_id, _ = await create(alice)  # 1
    assert (await alice.post(f"/moves/{move_id}/planner/regenerate")).status_code == 200  # 2
    assert (await alice.post(f"/moves/{move_id}/planner/regenerate")).status_code == 200  # 3
    r = await alice.post(f"/moves/{move_id}/planner/regenerate")
    assert r.status_code == 429 and r.json()["error"]["code"] == "RATE_LIMITED"
    assert int(r.headers["retry-after"]) >= 1
    assert (await alice.get(f"/moves/{move_id}/planner")).status_code == 200  # lecturas libres


async def test_item_writes_have_their_own_per_user_limit(make_env, make_user):
    env = make_env(rate_limit_planner_write="2/minute")
    alice = await make_user(env, "write@example.com")
    move_id, _ = await create(alice)
    path = f"/moves/{move_id}/planner/items"
    assert (await alice.post(path, {"title": "a", "due_date": FAR})).status_code == 201
    assert (await alice.post(path, {"title": "b", "due_date": FAR})).status_code == 201
    assert (await alice.post(path, {"title": "c", "due_date": FAR})).status_code == 429
    assert (await alice.get(path)).status_code == 200


async def test_the_limit_is_per_user_not_shared(make_env, make_user):
    env = make_env(rate_limit_planner_regenerate="1/minute")
    alice = await make_user(env, "a@example.com")
    bob = await make_user(env, "b@example.com")
    await create(alice)
    await create(bob)  # su propio cupo


async def test_unauthenticated_requests_do_not_consume_the_user_limit(make_env, make_user, client):
    env = make_env(rate_limit_planner_regenerate="2/minute")
    alice = await make_user(env, "anon@example.com")
    move_id, _ = await create(alice)
    anon = env.client()
    async with anon as c:
        for _ in range(5):
            assert (await c.post(f"{BASE}/moves/{move_id}/planner/regenerate")).status_code == 401
    assert (await alice.post(f"/moves/{move_id}/planner/regenerate")).status_code == 200


# --- Hoy según el reloj (caso 20) y logs sin contenido (CA-10) ------------------------------------


@pytest.mark.parametrize("tz", ["Pacific/Kiritimati", "Etc/GMT+12"])  # UTC+14 y UTC-12
async def test_case20_today_follows_the_configured_timezone(make_env, make_user, tz):
    """Mismo instante, distinto «hoy»: la tarea comprimida lleva la fecha de hoy en esa zona."""
    env = make_env(planner_timezone=tz)
    alice = await make_user(env, "tz@example.com")
    local_today = datetime.now(ZoneInfo(tz)).date()
    move_id, _ = await create(alice, move_date=(local_today + timedelta(days=12)).isoformat())
    soon = by_template(await items_of(alice, move_id), "empezar-embalar-no-esencial")  # −25 → hoy
    assert soon["due_date"] == local_today.isoformat() and soon["compressed"] is True


def test_an_unknown_planner_timezone_prevents_startup():
    from moveeasy.infrastructure.config import Settings

    with pytest.raises(ValueError, match="PLANNER_TIMEZONE"):
        Settings(_env_file=None, app_env="dev", planner_timezone="Mars/Olympus")


async def test_ca12_an_invalid_task_catalog_prevents_the_app_from_building(tmp_path):
    import json

    from moveeasy.infrastructure.config import Settings
    from moveeasy.infrastructure.planner_catalog import (
        DEFAULT_TASK_CATALOG_PATH,
        TaskCatalogLoadError,
    )
    from moveeasy.interfaces.api.composition import build_adapters

    raw = json.loads(DEFAULT_TASK_CATALOG_PATH.read_text("utf-8"))
    raw["tasks"][0]["priority"] = "urgentisima"
    bad = tmp_path / "catalog.json"
    bad.write_text(json.dumps(raw), "utf-8")
    with pytest.raises(TaskCatalogLoadError, match="fijar-fecha-y-modalidad"):
        build_adapters(Settings(_env_file=None, app_env="dev"), task_catalog_path=bad)


async def test_ca10_logs_never_contain_titles_or_notes(alice, caplog):
    with caplog.at_level(logging.DEBUG):
        move_id, _ = await create(alice)
        base = f"/moves/{move_id}/planner"
        made = (
            await alice.post(
                f"{base}/items",
                {"title": "Título secretísimo", "due_date": FAR, "note": "nota secretísima"},
            )
        ).json()
        await alice.patch(f"{base}/items/{made['id']}", {"note": "otra nota secretísima"})
        await alice.post(f"{base}/regenerate")
    assert "planner_saved" in caplog.text and "planner_regenerated" in caplog.text
    for secret in ("secretísim", "Reserva la empresa", "Revisa el preaviso"):
        assert secret not in caplog.text


async def test_the_openapi_exposes_no_owner_field_and_only_known_item_fields(env):
    schema = env.app.openapi()
    text = str(schema["components"]["schemas"])
    for name in ("PlannerUpsertRequest", "PlannerItemUpdateRequest", "PlannerItemCreateRequest"):
        props = schema["components"]["schemas"][name]["properties"]
        assert "owner_id" not in props and "user_id" not in props
    assert "owner_id" not in str(schema["components"]["schemas"]["PlannerItemResponse"])
    assert text
