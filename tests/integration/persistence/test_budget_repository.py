"""Repositorio y migración 0008 de las entradas del presupuesto contra Postgres real (spec 11 §10,
§12; AC-01, AC-16; caso 22). Cada operación se prueba también CON OTRO USUARIO."""

import asyncio
from dataclasses import replace
from datetime import timedelta

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from moveeasy.application.errors import ResourceNotFoundError
from moveeasy.domain.budget import BudgetInputs, Elevator, StoredBudgetInputs
from moveeasy.infrastructure.persistence.budget_repositories import SqlBudgetInputsRepository
from moveeasy.infrastructure.persistence.repositories import SqlMoveRepository, SqlUserRepository
from tests.integration.persistence.inventory_helpers import NOW, make_move
from tests.integration.persistence.test_inventory_migration import _config

pytestmark = pytest.mark.anyio

ENTRIES = BudgetInputs(
    "28079", "08019", origin_floor=3, destination_floor=1, origin_elevator=Elevator.NO,
    destination_elevator=Elevator.YES, distance_km_override=620, needs_disassembly_assembly=True,
    diy_helpers=2, diy_helpers_paid=True,
)  # fmt: skip


@pytest.fixture
def budgets(session_factory):
    return SqlBudgetInputsRepository(session_factory)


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


def stored(owner, move, inputs=ENTRIES, at=NOW) -> StoredBudgetInputs:
    return StoredBudgetInputs(move, owner, inputs, at, at)


async def test_upsert_creates_and_get_roundtrips_every_field(budgets, alice):
    owner, move = alice
    saved, created = await budgets.upsert(stored(owner, move))
    assert created is True and saved.inputs == ENTRIES
    assert (await budgets.get(owner, move)).inputs == ENTRIES


async def test_upsert_again_updates_and_keeps_created_at(budgets, alice):
    owner, move = alice
    await budgets.upsert(stored(owner, move))
    later = NOW + timedelta(hours=2)
    changed = replace(ENTRIES, origin_floor=7, distance_km_override=None, diy_helpers_paid=False)
    saved, created = await budgets.upsert(stored(owner, move, changed, later))
    assert created is False
    assert saved.inputs == changed and saved.created_at == NOW and saved.updated_at == later


async def test_case22_another_user_cannot_read_or_delete_the_inputs(budgets, alice, bob):
    owner, move = alice
    other, _ = bob
    await budgets.upsert(stored(owner, move))
    assert await budgets.get(other, move) is None
    assert await budgets.delete(other, move) is False
    assert await budgets.get(owner, move) is not None


async def test_case22_a_user_cannot_write_on_somebody_elses_move(budgets, alice, bob):
    owner, move = alice
    other, others_move = bob
    with pytest.raises(ResourceNotFoundError):
        await budgets.upsert(stored(owner, others_move))  # mi id de usuario, su mudanza
    with pytest.raises(ResourceNotFoundError):
        await budgets.upsert(stored(other, move))
    assert await budgets.get(other, others_move) is None and await budgets.get(owner, move) is None


async def test_an_upsert_on_a_move_with_inputs_of_another_owner_changes_nothing(
    budgets, alice, bob
):
    owner, move = alice
    other, _ = bob
    await budgets.upsert(stored(owner, move))
    with pytest.raises(ResourceNotFoundError):
        await budgets.upsert(stored(other, move, replace(ENTRIES, origin_floor=30)))
    assert (await budgets.get(owner, move)).inputs == ENTRIES


async def test_delete_removes_the_row_once(budgets, alice):
    owner, move = alice
    await budgets.upsert(stored(owner, move))
    assert await budgets.delete(owner, move) is True
    assert await budgets.delete(owner, move) is False and await budgets.get(owner, move) is None


async def test_deleting_the_move_deletes_the_inputs_in_cascade(budgets, session_factory, alice):
    owner, move = alice
    await budgets.upsert(stored(owner, move))
    assert await SqlMoveRepository(session_factory).delete(owner, move) is True
    assert await budgets.get(owner, move) is None


async def test_deleting_the_account_deletes_the_inputs_in_cascade(budgets, session_factory, alice):
    owner, move = alice
    await budgets.upsert(stored(owner, move))
    assert await SqlUserRepository(session_factory).delete(owner) is True
    async with session_factory() as session:
        count = (
            await session.execute(text("SELECT count(*) FROM moveeasy.budget_inputs"))
        ).scalar()
    assert count == 0


@pytest.mark.parametrize(
    "column_value",
    [
        ("origin_municipality", "2807"), ("destination_municipality", "abcde"),
        ("origin_floor", 31), ("destination_floor", -1), ("origin_elevator", "maybe"),
        ("distance_km_override", 0), ("distance_km_override", 3001), ("diy_helpers", 7),
    ],
)  # fmt: skip
async def test_the_database_enforces_the_input_ranges(
    budgets, session_factory, alice, column_value
):
    owner, move = alice
    await budgets.upsert(stored(owner, move))
    column, value = column_value
    async with session_factory() as session:
        with pytest.raises(IntegrityError):
            await session.execute(
                text(f"UPDATE moveeasy.budget_inputs SET {column} = :v WHERE move_id = :m"),  # noqa: S608
                {"v": value, "m": move},
            )
            await session.commit()


async def test_the_table_has_row_level_security_and_an_owner_index(session_factory):
    async with session_factory() as session:
        rls = (
            await session.execute(
                text("SELECT relrowsecurity FROM pg_class WHERE relname = 'budget_inputs'")
            )
        ).scalar()
        index = (
            await session.execute(
                text("SELECT 1 FROM pg_indexes WHERE indexname = 'ix_budget_inputs_owner_id'")
            )
        ).scalar()
    assert rls is True and index == 1


async def test_migration_0008_is_additive_and_reversible(database_url):
    config = _config(database_url)
    await asyncio.to_thread(command.downgrade, config, "0007")
    await asyncio.to_thread(command.upgrade, config, "head")
