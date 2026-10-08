"""Repositorios y migración 0007 del planificador contra Postgres real (spec 09 §7, §9, §12).

Cada operación se prueba también CON OTRO USUARIO: un recurso ajeno es indistinguible de uno
inexistente y no se modifica.
"""

import asyncio
from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.application.planner.ports import ChecklistChanges
from moveeasy.domain.exceptions import LimitReachedError, VersionConflictError
from moveeasy.domain.planner import (
    ChecklistItem,
    HousingOrigin,
    ItemStatus,
    MovePlanner,
    MovingMode,
    Phase,
    Profile,
    Tri,
)
from moveeasy.infrastructure.persistence.planner_repositories import (
    SqlChecklistRepository,
    SqlPlannerRepository,
)
from moveeasy.infrastructure.persistence.repositories import SqlMoveRepository, SqlUserRepository
from tests.integration.persistence.inventory_helpers import NOW, make_move
from tests.integration.persistence.test_inventory_migration import _config
from tests.unit.domain.planner_helpers import item as unit_item

pytestmark = pytest.mark.anyio
MOVE_DATE = date(2026, 12, 15)


@pytest.fixture
def planners(session_factory):
    return SqlPlannerRepository(session_factory)


@pytest.fixture
def checklist(session_factory):
    return SqlChecklistRepository(session_factory)


async def make_owner(session_factory, make_user, email):
    user = make_user(email)
    await SqlUserRepository(session_factory).add(user)
    move = make_move(user.id)
    await SqlMoveRepository(session_factory).add_with_limit(move, 5)
    return user.id, move.id


@pytest.fixture
async def alice(session_factory, make_user):
    return await make_owner(session_factory, make_user, "alice@example.com")


@pytest.fixture
async def bob(session_factory, make_user):
    return await make_owner(session_factory, make_user, "bob@example.com")


def planner_for(owner, move, **kw) -> MovePlanner:
    base = {
        "move_id": move, "owner_id": owner, "move_date": MOVE_DATE, "profile": Profile(),
        "version": 1, "catalog_version": 1, "created_at": NOW, "updated_at": NOW,
    }  # fmt: skip
    return MovePlanner(**{**base, **kw})


def item_for(owner, move, template="a", **kw) -> ChecklistItem:
    custom = template is None
    done = kw.get("status") is ItemStatus.DONE
    base = unit_item(template or "x", custom=custom, id_=uuid4(), **kw)
    return replace(
        base, owner_id=owner, move_id=move, created_at=NOW, updated_at=NOW,
        completed_at=NOW if done else None,
    )  # fmt: skip


# --- Planificador: crear y leer ---------------------------------------------------------------


async def test_create_and_get_roundtrip_with_every_profile_field(planners, alice):
    owner, move = alice
    profile = Profile(
        moving_mode=MovingMode.MIXED, housing_origin=HousingOrigin.RENTED,
        elevator_origin=Tri.YES, elevator_destination=Tri.NO, change_municipality=True,
        has_pets=True, has_school_children=True, needs_storage=True,
    )  # fmt: skip
    await planners.create(planner_for(owner, move, profile=profile), [item_for(owner, move, "a")])
    saved = await planners.get(owner, move)
    assert saved == planner_for(owner, move, profile=profile)


async def test_ca8_another_user_cannot_read_or_delete_the_planner(planners, alice, bob):
    owner, move = alice
    other, _ = bob
    await planners.create(planner_for(owner, move), [])
    assert await planners.get(other, move) is None
    assert await planners.delete(other, move) is False
    assert await planners.get(owner, move) is not None


async def test_creating_twice_is_a_version_conflict_not_a_duplicate(planners, alice):
    owner, move = alice
    await planners.create(planner_for(owner, move), [])
    with pytest.raises(VersionConflictError):
        await planners.create(planner_for(owner, move), [])


async def test_a_planner_cannot_be_created_on_somebody_elses_move(planners, alice, bob):
    owner, _ = alice
    _, bobs_move = bob
    with pytest.raises(ResourceNotFoundError):
        await planners.create(planner_for(owner, bobs_move), [])


async def test_creating_the_planner_and_its_items_is_one_transaction(planners, checklist, alice):
    owner, move = alice
    duplicated = [item_for(owner, move, "a"), item_for(owner, move, "a")]  # viola la unicidad
    with pytest.raises(VersionConflictError):
        await planners.create(planner_for(owner, move), duplicated)
    assert await planners.get(owner, move) is None and await checklist.list_items(owner, move) == []


# --- Actualizar: versión optimista y transacción (CA-9) --------------------------------------


async def test_ca9_update_applies_changes_and_bumps_the_version(planners, checklist, alice):
    owner, move = alice
    old = item_for(owner, move, "old")
    keep = item_for(owner, move, "keep")
    await planners.create(planner_for(owner, move), [old, keep])
    changed = replace(keep, title="Nuevo título", due_date=date(2026, 12, 1), compressed=True)
    new = item_for(owner, move, "new")
    await planners.update(
        planner_for(owner, move, version=2, move_date=date(2026, 12, 20)), 1,
        ChecklistChanges(creates=(new,), updates=(changed,), removes=(old.id,)),
    )  # fmt: skip
    got = {i.template_id: i for i in await checklist.list_items(owner, move)}
    assert set(got) == {"keep", "new"}
    assert (got["keep"].title, got["keep"].due_date, got["keep"].compressed) == (
        "Nuevo título", date(2026, 12, 1), True,
    )  # fmt: skip
    saved = await planners.get(owner, move)
    assert (saved.version, saved.move_date) == (2, date(2026, 12, 20))


async def test_ca9_a_stale_expected_version_changes_nothing(planners, checklist, alice):
    owner, move = alice
    seed = item_for(owner, move, "a")
    await planners.create(planner_for(owner, move), [seed])
    with pytest.raises(VersionConflictError):
        await planners.update(
            planner_for(owner, move, version=6), 5,
            ChecklistChanges(creates=(item_for(owner, move, "b"),), removes=(seed.id,)),
        )  # fmt: skip
    assert [i.template_id for i in await checklist.list_items(owner, move)] == ["a"]
    assert (await planners.get(owner, move)).version == 1


async def test_ca9_two_concurrent_updates_with_the_same_version_only_one_wins(
    planners, checklist, alice
):
    owner, move = alice
    await planners.create(planner_for(owner, move), [])

    async def attempt(template):
        try:
            await planners.update(
                planner_for(owner, move, version=2), 1,
                ChecklistChanges(creates=(item_for(owner, move, template),)),
            )  # fmt: skip
            return "ok"
        except VersionConflictError:
            return "conflict"

    results = await asyncio.gather(*(attempt(f"t{i}") for i in range(6)))
    assert results.count("ok") == 1 and results.count("conflict") == 5
    assert len(await checklist.list_items(owner, move)) == 1


async def test_a_failure_in_the_middle_rolls_back_the_whole_update(planners, checklist, alice):
    owner, move = alice
    keep = item_for(owner, move, "keep")
    await planners.create(planner_for(owner, move), [keep])
    dup = item_for(owner, move, "keep")  # misma plantilla: rompe la unicidad al insertar
    with pytest.raises(VersionConflictError):
        await planners.update(
            planner_for(owner, move, version=2, move_date=date(2027, 1, 1)), 1,
            ChecklistChanges(
                creates=(item_for(owner, move, "other"), dup),
                updates=(replace(keep, title="cambiado"),),
            ),
        )  # fmt: skip
    items = await checklist.list_items(owner, move)
    assert [(i.template_id, i.title) for i in items] == [("keep", keep.title)]
    saved = await planners.get(owner, move)
    assert (saved.version, saved.move_date) == (1, MOVE_DATE)


async def test_update_never_overwrites_or_removes_what_the_user_closed_meanwhile(
    planners, checklist, alice
):
    owner, move = alice
    seen_pending = item_for(owner, move, "a")
    removable = item_for(owner, move, "b")
    await planners.create(planner_for(owner, move), [seen_pending, removable])
    # entre la lectura y la escritura el usuario las marca como hechas
    for it in (seen_pending, removable):
        await checklist.save_item(replace(it, status=ItemStatus.DONE, completed_at=NOW))
    await planners.update(
        planner_for(owner, move, version=2), 1,
        ChecklistChanges(updates=(replace(seen_pending, title="pisado"),), removes=(removable.id,)),
    )  # fmt: skip
    got = {i.template_id: i for i in await checklist.list_items(owner, move)}
    assert got["a"].title == seen_pending.title and got["a"].status is ItemStatus.DONE
    assert "b" in got  # no se borra una tarea hecha


async def test_update_on_another_users_planner_conflicts_and_changes_nothing(planners, alice, bob):
    owner, move = alice
    other, _ = bob
    await planners.create(planner_for(owner, move), [])
    with pytest.raises(VersionConflictError):
        await planners.update(planner_for(other, move, version=2), 1, ChecklistChanges())
    assert (await planners.get(owner, move)).version == 1


# --- Tareas: lectura y escritura acotadas por usuario y mudanza -------------------------------


async def test_ca8_items_are_scoped_by_owner_and_move(planners, checklist, alice, bob):
    owner, move = alice
    other, other_move = bob
    mine = item_for(owner, move, "a")
    theirs = item_for(other, other_move, "a")
    await planners.create(planner_for(owner, move), [mine])
    await planners.create(planner_for(other, other_move), [theirs])
    assert [i.id for i in await checklist.list_items(owner, move)] == [mine.id]
    assert await checklist.list_items(other, move) == []
    assert await checklist.get_item(other, move, mine.id) is None
    assert await checklist.get_item(owner, other_move, mine.id) is None
    assert await checklist.save_item(replace(mine, owner_id=other, note="hack")) is False
    assert (await checklist.get_item(owner, move, mine.id)).note == ""


async def test_save_item_persists_state_note_date_and_completion_time(planners, checklist, alice):
    owner, move = alice
    it = item_for(owner, move, "a")
    await planners.create(planner_for(owner, move), [it])
    done_at = datetime(2026, 10, 8, 9, 30, tzinfo=UTC)
    await checklist.save_item(
        replace(it, status=ItemStatus.DONE, completed_at=done_at, note="ojo <b>x</b>",
                due_date=date(2026, 11, 2), due_date_overridden=True, phase=Phase.AFTER)
    )  # fmt: skip
    got = await checklist.get_item(owner, move, it.id)
    assert (got.status, got.completed_at, got.note) == (ItemStatus.DONE, done_at, "ojo <b>x</b>")
    assert (got.due_date, got.due_date_overridden, got.phase) == (
        date(2026, 11, 2),
        True,
        Phase.AFTER,
    )
    assert got.title == it.title  # save_item no toca los campos de la plantilla


async def test_case14_custom_limits_hold_even_under_concurrency(planners, checklist, alice):
    owner, move = alice
    await planners.create(planner_for(owner, move), [item_for(owner, move, "a")])

    async def add(n):
        try:
            await checklist.add_custom(item_for(owner, move, None, title=f"t{n}"), 3, 300)
            return "ok"
        except LimitReachedError:
            return "limit"

    results = await asyncio.gather(*(add(n) for n in range(8)))
    assert results.count("ok") == 3 and results.count("limit") == 5
    items = await checklist.list_items(owner, move)
    assert sum(1 for i in items if i.is_custom) == 3


async def test_case14_the_total_limit_counts_template_and_custom_items(planners, checklist, alice):
    owner, move = alice
    await planners.create(planner_for(owner, move), [item_for(owner, move, t) for t in "abc"])
    await checklist.add_custom(item_for(owner, move, None), 100, 4)
    with pytest.raises(LimitReachedError):
        await checklist.add_custom(item_for(owner, move, None), 100, 4)
    assert len(await checklist.list_items(owner, move)) == 4


async def test_add_custom_without_a_planner_is_not_found(checklist, alice):
    owner, move = alice
    with pytest.raises(ResourceNotFoundError):
        await checklist.add_custom(item_for(owner, move, None), 100, 300)


async def test_case12_delete_custom_only_removes_custom_tasks_of_the_owner(
    planners, checklist, alice, bob
):
    owner, move = alice
    other, _ = bob
    template = item_for(owner, move, "a")
    custom = item_for(owner, move, None)
    await planners.create(planner_for(owner, move), [template, custom])
    assert await checklist.delete_custom(owner, move, template.id) is False  # de plantilla
    assert await checklist.delete_custom(other, move, custom.id) is False  # ajena
    assert await checklist.delete_custom(owner, move, custom.id) is True
    assert await checklist.delete_custom(owner, move, custom.id) is False
    assert [i.id for i in await checklist.list_items(owner, move)] == [template.id]


# --- Cascada y borrado (D9, CA-11) ------------------------------------------------------------


async def test_d9_deleting_the_planner_removes_its_items_only(planners, checklist, alice, bob):
    owner, move = alice
    other, other_move = bob
    await planners.create(planner_for(owner, move), [item_for(owner, move, "a")])
    await planners.create(planner_for(other, other_move), [item_for(other, other_move, "a")])
    assert await planners.delete(owner, move) is True
    assert await planners.delete(owner, move) is False
    assert await checklist.list_items(owner, move) == []
    assert len(await checklist.list_items(other, other_move)) == 1


async def test_d9_deleting_the_move_cascades_to_planner_and_items(
    planners, checklist, session_factory, alice
):
    owner, move = alice
    await planners.create(planner_for(owner, move), [item_for(owner, move, "a")])
    assert await SqlMoveRepository(session_factory).delete(owner, move) is True
    assert await planners.get(owner, move) is None and await checklist.list_items(owner, move) == []


async def test_d9_deleting_the_account_cascades_to_everything(
    planners, checklist, session_factory, engine, alice
):
    owner, move = alice
    await planners.create(planner_for(owner, move), [item_for(owner, move, "a")])
    assert await SqlUserRepository(session_factory).delete(owner) is True
    async with engine.connect() as conn:
        for table in ("planners", "checklist_items"):
            rows = (await conn.execute(text(f"SELECT count(*) FROM moveeasy.{table}"))).scalar_one()  # noqa: S608
            assert rows == 0, table


# --- Migración 0007 --------------------------------------------------------------------------


async def test_the_migration_creates_both_tables_with_rls_and_no_policies(engine):
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT c.relname, c.relrowsecurity, "
                    "(SELECT count(*) FROM pg_policies p WHERE p.tablename = c.relname "
                    "AND p.schemaname = 'moveeasy') "
                    "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'moveeasy' AND c.relname IN ('planners', 'checklist_items')"
                )
            )
        ).all()
    assert sorted(rows) == [("checklist_items", True, 0), ("planners", True, 0)]


async def test_database_constraints_reject_inconsistent_rows(planners, checklist, engine, alice):
    owner, move = alice
    await planners.create(planner_for(owner, move), [])
    base = (
        "INSERT INTO moveeasy.checklist_items (id, move_id, owner_id, template_id, title, "
        "description, phase, due_date, status, priority, is_custom, compressed, "
        "due_date_overridden, note, sort_order, completed_at, created_at, updated_at) VALUES "
        "(gen_random_uuid(), :m, :o, {template}, 't', '', {phase}, '2026-11-01', {status}, "
        "'normal', {custom}, false, false, '', 1, {done}, now(), now())"
    )
    bad = [
        dict(template="'x'", phase="'1_month'", status="'pending'", custom="true", done="NULL"),
        dict(template="NULL", phase="'1_month'", status="'pending'", custom="false", done="NULL"),
        dict(template="'x'", phase="'otra'", status="'pending'", custom="false", done="NULL"),
        dict(template="'x'", phase="'1_month'", status="'hecha'", custom="false", done="NULL"),
        dict(template="'x'", phase="'1_month'", status="'done'", custom="false", done="NULL"),
        dict(template="'x'", phase="'1_month'", status="'pending'", custom="false", done="now()"),
    ]
    for fields in bad:
        with pytest.raises(IntegrityError):
            async with engine.begin() as conn:
                await conn.execute(text(base.format(**fields)), {"m": move, "o": owner})  # noqa: S608


async def test_the_migration_is_additive_and_reversible(engine, database_url):
    config = _config(database_url)
    await asyncio.to_thread(command.downgrade, config, "0006")
    async with engine.connect() as conn:
        left = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM information_schema.tables WHERE table_schema='moveeasy' "
                    "AND table_name IN ('planners', 'checklist_items')"
                )
            )
        ).scalar_one()
    assert left == 0
    await asyncio.to_thread(command.upgrade, config, "head")
    async with engine.connect() as conn:
        assert (
            await conn.execute(text("SELECT count(*) FROM moveeasy.planners"))
        ).scalar_one() == 0
